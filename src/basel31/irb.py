"""Internal ratings based (IRB) capital for residential mortgages.

Used only to show how the output floor bites: a bank with approved
models computes RWA from its own PD and LGD estimates, then compares
the result with a percentage of the standardised figure.

Basel formula for residential mortgages (asset correlation R = 0.15):
    K = LGD * N[(G(PD) + sqrt(R) * G(0.999)) / sqrt(1 - R)] - PD * LGD
    RWA = K * 12.5 * EAD
Input floors under the PRA rules from 2027: PD of 0.10% for UK
residential mortgages and LGD of 5%. The 1.06 scaling factor that
applied under the CRR is removed in Basel 3.1.
"""
import numpy as np
from scipy.stats import norm

R_MORTGAGE = 0.15
PD_FLOOR = 0.0010
LGD_FLOOR = 0.05
OUTPUT_FLOOR = {2027: 0.60, 2028: 0.65, 2029: 0.70, 2030: 0.725}


def irb_rwa(pd_, lgd, ead, scaling: float = 1.0, apply_floors: bool = True):
    pd_, lgd, ead = (np.asarray(a, float) for a in (pd_, lgd, ead))
    if apply_floors:
        pd_, lgd = np.maximum(pd_, PD_FLOOR), np.maximum(lgd, LGD_FLOOR)
    k = lgd * norm.cdf((norm.ppf(pd_) + np.sqrt(R_MORTGAGE) * norm.ppf(0.999))
                       / np.sqrt(1 - R_MORTGAGE)) - pd_ * lgd
    return k * 12.5 * ead * scaling


def floored_rwa(modelled: float, standardised: float, year: int) -> float:
    """RWA an IRB bank reports: the higher of its model and the floor."""
    return max(modelled, OUTPUT_FLOOR[year] * standardised)
