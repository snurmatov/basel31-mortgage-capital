"""Risk-weight rules for UK residential mortgages.

Two regimes are coded side by side so the same loan tape can be run
through both:

1. The UK CRR standardised approach in force until 31 December 2026.
   The part of a loan up to 80% of the property value is weighted 35%;
   any excess is weighted as an unsecured retail exposure (75%).

2. The PRA's Basel 3.1 standardised approach (PS1/26, in force from
   1 January 2027) for regulatory residential real estate.
   - Repayment NOT materially dependent on the property's cash flows
     (a loan on the borrower's own home, and loans to an individual
     within the three-property limit, which counts let properties with
     any lender and is assessed at origination):
     "loan splitting". 20% on the part up to 55% of the property value,
     and the counterparty weight (75% for an individual) on the rest.
     A senior charge held by another lender uses up part of the 55%.
   - Repayment materially dependent on those cash flows (portfolio
     landlords): one "whole loan" risk weight set by LTV, from 30% to
     105%. The PRA split the Basel 60-80% band in two (40% and 50%).

Property value: the value at origination. It must be marked down when
the market falls by more than 10%, and refreshed at least every five
years (the backstop). Small rises between those dates do not count.
"""
import numpy as np
import pandas as pd

RETAIL_RW = 0.75           # individual borrower, unsecured part
CRR_SECURED_RW = 0.35
CRR_SECURED_LTV = 0.80
SPLIT_RW = 0.20
SPLIT_LTV = 0.55

# Upper LTV bound (inclusive) -> whole-loan risk weight, PRA Basel 3.1.
WHOLE_LOAN_TABLE = [(0.50, 0.30), (0.60, 0.35), (0.70, 0.40), (0.80, 0.50),
                    (0.90, 0.60), (1.00, 0.75), (np.inf, 1.05)]

NOT_DEPENDENT = {"OWNER_OCCUPIED", "BTL_SMALL_LANDLORD"}
DEPENDENT = {"BTL_PORTFOLIO_LANDLORD"}


def crr_rwa(balance, value):
    """UK CRR: 35% up to 80% of value, 75% on the excess."""
    balance, value = np.asarray(balance, float), np.asarray(value, float)
    secured = np.minimum(balance, CRR_SECURED_LTV * value)
    return CRR_SECURED_RW * secured + RETAIL_RW * (balance - secured)


def loan_split_rwa(balance, value, prior_charge=0.0):
    """Basel 3.1 loan splitting. A senior charge reduces the 55% band."""
    balance, value = np.asarray(balance, float), np.asarray(value, float)
    band = np.maximum(SPLIT_LTV * value - np.asarray(prior_charge, float), 0.0)
    secured = np.minimum(balance, band)
    return SPLIT_RW * secured + RETAIL_RW * (balance - secured)


def whole_loan_rw(ltv):
    """Basel 3.1 whole-loan risk weight for cash-flow-dependent lending."""
    ltv = np.asarray(ltv, float)
    bounds = np.array([b for b, _ in WHOLE_LOAN_TABLE])
    weights = np.array([w for _, w in WHOLE_LOAN_TABLE])
    # side="left" makes each upper bound inclusive (LTV of exactly 50% -> 30%).
    return weights[np.searchsorted(bounds, np.round(ltv, 10), side="left")]


def basel31_rwa(tape: pd.DataFrame, value_col: str = "reg_value") -> np.ndarray:
    """Basel 3.1 standardised RWA for every loan on the tape."""
    unknown = set(tape["segment"]) - NOT_DEPENDENT - DEPENDENT
    if unknown:
        raise ValueError(f"Unknown segment(s): {unknown}")
    bal, val = tape["balance"].to_numpy(float), tape[value_col].to_numpy(float)
    prior = tape["prior_charge"].to_numpy(float) if "prior_charge" in tape else 0.0
    split = loan_split_rwa(bal, val, prior)
    whole = whole_loan_rw((bal + prior) / val) * bal
    return np.where(tape["segment"].isin(DEPENDENT), whole, split)


def regulatory_value(orig_value, orig_year, hpi: pd.Series, as_of_year: int,
                     shock: float = 0.0):
    """Property value the rules allow at the reporting date.

    - Start from the value at origination.
    - Five-year backstop: at each fifth anniversary the value is refreshed
      to the indexed market value at that date.
    - A house-price shock at the reporting date counts only if it takes the
      market value more than 10% below the value currently in use; the
      property is then revalued to the shocked market value.
    """
    orig_value = np.asarray(orig_value, float)
    orig_year = np.asarray(orig_year, int)
    age = as_of_year - orig_year
    last_reval_year = orig_year + (age // 5) * 5
    idx = hpi.reindex(range(int(hpi.index.min()), as_of_year + 1)).to_numpy()
    base = int(hpi.index.min())
    in_use = orig_value * idx[last_reval_year - base] / idx[orig_year - base]
    market = orig_value * idx[as_of_year - base] / idx[orig_year - base] * (1 + shock)
    return np.where(market < 0.9 * in_use, market, in_use), market
