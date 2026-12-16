"""Build a synthetic loan tape for Calder Bank plc (fictional).

Calder Bank is an imaginary UK challenger bank with a residential
mortgage book of about GBP 3.2bn. No real bank, borrower or property is
used. The mix is set to look like a UK specialist lender: mostly
owner-occupied lending, with a large buy-to-let book split between small
landlords (up to three let properties) and portfolio landlords.
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
rng = np.random.default_rng(20270101)
AS_OF = 2026
N = 18_000

# Illustrative UK house price index (not ONS data): steady growth, a
# pandemic-era jump, a dip in 2023 and a modest recovery.
hpi = pd.Series({2015: 100, 2016: 106, 2017: 111, 2018: 114, 2019: 116, 2020: 120,
                 2021: 131, 2022: 142, 2023: 139, 2024: 143, 2025: 147, 2026: 151},
                name="hpi")
hpi.rename_axis("year").to_csv(DATA / "house_price_index.csv")

segment = rng.choice(["OWNER_OCCUPIED", "BTL_SMALL_LANDLORD", "BTL_PORTFOLIO_LANDLORD"],
                     size=N, p=[0.62, 0.20, 0.18])
orig_year = rng.choice(np.arange(2016, 2027), size=N,
                       p=np.array([3, 4, 5, 6, 8, 10, 12, 11, 12, 14, 15]) / 100)
oo = segment == "OWNER_OCCUPIED"
# Origination LTV: owner-occupiers borrow up to 95%; buy-to-let is capped at 80%.
ltv0 = np.where(oo, np.clip(rng.beta(5.5, 2.6, N) * 0.98, 0.25, 0.95),
                np.clip(rng.beta(7.0, 3.2, N) * 0.86, 0.30, 0.80))
value0 = np.round(np.exp(rng.normal(np.where(oo, 12.45, 12.30), 0.45, N)), -3)
loan0 = ltv0 * value0
# Owner-occupied loans repay capital (25-year term); most buy-to-let is interest-only.
age = AS_OF - orig_year
interest_only = np.where(oo, rng.random(N) < 0.08, rng.random(N) < 0.85)
rate = 0.045
annuity_left = (1 - (1 + rate) ** -(25 - age)) / (1 - (1 + rate) ** -25)
balance = np.round(np.where(interest_only, loan0, loan0 * annuity_left), 2)
# A few second-charge loans sit behind another lender's first charge.
second = oo & (rng.random(N) < 0.03)
prior_charge = np.where(second, np.round(0.30 * value0, 2), 0.0)
balance = np.where(second, np.round(0.20 * value0, 2), balance)

tape = pd.DataFrame({
    "loan_id": [f"CB{n:06d}" for n in range(1, N + 1)],
    "segment": segment, "orig_year": orig_year, "orig_value": value0,
    "orig_ltv": np.round(np.where(second, 0.50, ltv0), 4),
    "interest_only": interest_only, "balance": balance, "prior_charge": prior_charge,
})
# Internal model estimates (for the output-floor illustration only).
cur_ltv = (tape.balance + tape.prior_charge) / (tape.orig_value * hpi[AS_OF] / hpi[tape.orig_year].to_numpy())
tape["pd"] = np.round(np.clip(0.006 + 0.03 * np.clip(cur_ltv - 0.5, 0, None) ** 1.5
                              + np.where(oo, 0, 0.002) + rng.gamma(1.5, 0.002, N), 0.0005, 0.20), 5)
tape["lgd"] = np.round(np.clip(0.10 + 0.35 * np.clip(cur_ltv - 0.6, 0, None), 0.03, 0.45), 4)
tape.to_csv(DATA / "loan_tape.csv", index=False)

pd.DataFrame([("cet1_capital", 282_000_000), ("other_rwa", 760_000_000)],
             columns=["item", "gbp"]).to_csv(DATA / "bank_position.csv", index=False)
print(f"{N:,} loans, balance GBP {tape.balance.sum()/1e9:.2f}bn")
print(tape.groupby("segment").balance.agg(["count", "sum"]))
