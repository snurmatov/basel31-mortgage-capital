import numpy as np
import pandas as pd
import pytest

from src.basel31.rules import (crr_rwa, loan_split_rwa, whole_loan_rw, basel31_rwa,
                               regulatory_value)
from src.basel31.irb import irb_rwa, floored_rwa
import run_analysis


def test_pra_worked_example_1_loan_splitting():
    # PRA SS10/13 (Jan 2026 update), para 5.13, example 1: GBP 80,000 loan on a
    # GBP 100,000 home. 20% on 55,000 and 75% on 25,000 = RWA 29,750 (37.19%).
    assert loan_split_rwa(80_000, 100_000) == pytest.approx(29_750)
    assert loan_split_rwa(80_000, 100_000) / 80_000 == pytest.approx(0.3719, abs=1e-4)


def test_pra_worked_example_3_senior_charge_held_by_another_firm():
    # Example 3: a GBP 10,000 senior charge cuts the 20% band to 45,000.
    # The firm's own exposure is 70,000: 45,000 at 20% + 25,000 at 75% = 27,750 (39.64%).
    assert loan_split_rwa(70_000, 100_000, prior_charge=10_000) == pytest.approx(27_750)


def test_crr_35_percent_up_to_80_ltv_then_75():
    assert crr_rwa(80_000, 100_000) == pytest.approx(28_000)
    assert crr_rwa(90_000, 100_000) == pytest.approx(28_000 + 7_500)


def test_whole_loan_table_and_inclusive_bounds():
    ltv = [0.45, 0.50, 0.55, 0.65, 0.75, 0.80, 0.85, 0.95, 1.10]
    assert list(whole_loan_rw(ltv)) == [0.30, 0.30, 0.35, 0.40, 0.50, 0.50, 0.60, 0.75, 1.05]


def test_break_even_ltv_for_owner_occupiers_is_about_75_6_percent():
    # Loan splitting equals the CRR's 35% where 0.75 - 0.3025 / LTV = 0.35.
    ltv = 0.3025 / 0.40
    assert ltv == pytest.approx(0.75625)
    assert loan_split_rwa(ltv, 1.0) / ltv == pytest.approx(0.35)
    assert loan_split_rwa(0.70, 1.0) / 0.70 < 0.35 < loan_split_rwa(0.80, 1.0) / 0.80


def test_segment_routing_and_unknown_segment():
    tape = pd.DataFrame({"segment": ["OWNER_OCCUPIED", "BTL_SMALL_LANDLORD", "BTL_PORTFOLIO_LANDLORD"],
                         "balance": [75_000.0] * 3, "reg_value": [100_000.0] * 3, "prior_charge": [0.0] * 3})
    rwa = basel31_rwa(tape)
    assert rwa[0] == rwa[1] == pytest.approx(0.2 * 55_000 + 0.75 * 20_000)
    assert rwa[2] == pytest.approx(0.50 * 75_000)
    with pytest.raises(ValueError):
        basel31_rwa(tape.assign(segment="HOLIDAY_LET"))


def test_valuation_rule_backstop_and_ten_percent_trigger():
    hpi = pd.Series({2019: 100, 2020: 104, 2021: 110, 2022: 120, 2023: 118, 2024: 121, 2025: 125, 2026: 130})
    # 2024 loan: no backstop yet, so the origination value stays despite a 7% market rise.
    used, market = regulatory_value([200_000], [2024], hpi, 2026)
    assert used[0] == 200_000 and market[0] == pytest.approx(200_000 * 130 / 121)
    # 2020 loan: refreshed at its fifth anniversary (2025) to the indexed value.
    used, _ = regulatory_value([200_000], [2020], hpi, 2026)
    assert used[0] == pytest.approx(200_000 * 125 / 104)
    # A 5% fall leaves the value in use; a 25% fall forces a revaluation.
    assert regulatory_value([200_000], [2024], hpi, 2026, shock=-0.05)[0][0] == 200_000
    used, market = regulatory_value([200_000], [2024], hpi, 2026, shock=-0.25)
    assert used[0] == market[0] < 200_000


def test_irb_formula_and_input_floors():
    # PD 1%, LGD 15%: the Basel residential mortgage formula gives a risk weight near 18.8%.
    assert irb_rwa(0.01, 0.15, 100.0) / 100 == pytest.approx(0.1884, abs=2e-3)
    # A PD below the 0.10% floor is lifted to it.
    assert irb_rwa(0.0002, 0.15, 100.0) == pytest.approx(irb_rwa(0.0010, 0.15, 100.0))
    assert irb_rwa(0.0002, 0.15, 100.0, apply_floors=False) < irb_rwa(0.0010, 0.15, 100.0)


def test_output_floor():
    assert floored_rwa(100.0, 200.0, 2027) == 120.0     # 60% of 200 binds
    assert floored_rwa(160.0, 200.0, 2030) == 160.0     # 72.5% of 200 = 145 does not


def test_end_to_end(capsys):
    t, seg, band, capital, floor, stress, pricing, h = run_analysis.main()
    capsys.readouterr()
    assert h["loans"] == 18_000
    assert t.rwa_b31.sum() == pytest.approx(seg.loc["Total", "rwa_b31"])
    assert h["rw_b31"] < h["rw_crr"]                      # the book as a whole gains
    assert h["segments"]["Buy-to-let, portfolio landlord"]["chg"] > 0   # this segment loses
    assert stress.rwa_b31.iloc[1] == stress.rwa_b31.iloc[0]            # 5% fall: no revaluation
    assert stress.rwa_b31.is_monotonic_increasing
