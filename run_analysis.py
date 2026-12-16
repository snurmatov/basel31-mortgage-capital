"""Basel 3.1 impact on Calder Bank's mortgage book (fictional bank).

1. Risk-weight every loan under the UK CRR and under Basel 3.1.
2. Show the effect on the CET1 ratio for a standardised bank.
3. Show how the output floor would bite if the same book were on IRB.
4. Stress house prices and show how the Basel 3.1 valuation rule
   changes the sensitivity of capital.
5. Write an Excel pack, charts and the headline figures.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.basel31.rules import crr_rwa, basel31_rwa, regulatory_value
from src.basel31.irb import irb_rwa, floored_rwa, OUTPUT_FLOOR

ROOT = Path(__file__).parent
DATA, OUT = ROOT / "data", ROOT / "output"
AS_OF = 2026
LABEL = {"OWNER_OCCUPIED": "Owner-occupied", "BTL_SMALL_LANDLORD": "Buy-to-let, small landlord",
         "BTL_PORTFOLIO_LANDLORD": "Buy-to-let, portfolio landlord"}
BANDS = [0, .5, .6, .7, .8, .9, 1.0, 9]
BAND_NAMES = ["<=50%", "50-60%", "60-70%", "70-80%", "80-90%", "90-100%", ">100%"]


def load():
    tape = pd.read_csv(DATA / "loan_tape.csv")
    hpi = pd.read_csv(DATA / "house_price_index.csv", index_col="year")["hpi"]
    pos = pd.read_csv(DATA / "bank_position.csv").set_index("item")["gbp"]
    return tape, hpi, pos


def risk_weight(tape, hpi, shock=0.0):
    t = tape.copy()
    # CRR: firms may index property values, so the CRR run uses the current market value.
    t["reg_value"], t["market_value"] = regulatory_value(t.orig_value, t.orig_year, hpi, AS_OF, shock)
    t["ltv_crr"] = (t.balance + t.prior_charge) / t.market_value
    t["ltv_b31"] = (t.balance + t.prior_charge) / t.reg_value
    t["rwa_crr"] = crr_rwa(t.balance, np.maximum(t.market_value - t.prior_charge, 0))
    t["rwa_b31"] = basel31_rwa(t)
    return t


def main():
    tape, hpi, pos = load()
    t = risk_weight(tape, hpi)
    t["ltv_band"] = pd.cut(t.ltv_b31, BANDS, labels=BAND_NAMES)
    t["segment_name"] = t.segment.map(LABEL)

    seg = t.groupby("segment_name").agg(loans=("loan_id", "count"), balance=("balance", "sum"),
                                        rwa_crr=("rwa_crr", "sum"), rwa_b31=("rwa_b31", "sum"))
    seg.loc["Total"] = seg.sum()
    seg["rw_crr"], seg["rw_b31"] = seg.rwa_crr / seg.balance, seg.rwa_b31 / seg.balance
    seg["rwa_change"] = seg.rwa_b31 - seg.rwa_crr
    seg["rwa_change_pct"] = seg.rwa_change / seg.rwa_crr

    band = t.groupby(["segment_name", "ltv_band"], observed=True).agg(
        balance=("balance", "sum"), rwa_crr=("rwa_crr", "sum"), rwa_b31=("rwa_b31", "sum")).reset_index()
    band["rw_crr"], band["rw_b31"] = band.rwa_crr / band.balance, band.rwa_b31 / band.balance

    # 2. Standardised bank: CET1 ratio before and after.
    mort_crr, mort_b31 = seg.loc["Total", "rwa_crr"], seg.loc["Total", "rwa_b31"]
    cet1 = pos.cet1_capital
    ratio_crr = cet1 / (mort_crr + pos.other_rwa)
    ratio_b31 = cet1 / (mort_b31 + pos.other_rwa)
    capital = pd.DataFrame({
        "Measure": ["Mortgage balance", "Mortgage RWA", "Average mortgage risk weight", "Other RWA (held constant)",
                    "Total RWA", "CET1 capital", "CET1 ratio"],
        "UK CRR (to 31 Dec 2026)": [seg.loc["Total", "balance"], mort_crr, mort_crr / seg.loc["Total", "balance"],
                                    pos.other_rwa, mort_crr + pos.other_rwa, cet1, ratio_crr],
        "Basel 3.1 (from 1 Jan 2027)": [seg.loc["Total", "balance"], mort_b31, mort_b31 / seg.loc["Total", "balance"],
                                        pos.other_rwa, mort_b31 + pos.other_rwa, cet1, ratio_b31],
    })

    # 3. Output floor if the mortgage book were on IRB.
    irb_now = irb_rwa(t.pd, t.lgd, t.balance, scaling=1.06, apply_floors=False).sum()
    irb_b31 = irb_rwa(t.pd, t.lgd, t.balance).sum()
    floor = pd.DataFrame([{
        "year": y, "floor": f, "irb_rwa": irb_b31, "floor_amount": f * mort_b31,
        "reported_rwa": floored_rwa(irb_b31, mort_b31, y),
        "floor_binds": f * mort_b31 > irb_b31,
        "add_on": max(f * mort_b31 - irb_b31, 0),
    } for y, f in OUTPUT_FLOOR.items()])
    floor["effective_rw"] = floor.reported_rwa / seg.loc["Total", "balance"]

    # 4. House price stress.
    rows, base_value = [], t.reg_value.to_numpy()
    for shock in (0.0, -0.05, -0.15, -0.25, -0.35):
        s = risk_weight(tape, hpi, shock)
        rows.append({"house_price_shock": shock, "rwa_crr": s.rwa_crr.sum(), "rwa_b31": s.rwa_b31.sum(),
                     "cet1_crr": cet1 / (s.rwa_crr.sum() + pos.other_rwa),
                     "cet1_b31": cet1 / (s.rwa_b31.sum() + pos.other_rwa),
                     "loans_revalued_b31": int((s.reg_value < base_value - 0.01).sum())})
    stress = pd.DataFrame(rows)

    # 5. Capital needed per GBP 100,000 lent, by LTV, at a 14% CET1 target.
    ltvs = np.array([0.50, 0.60, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95])
    loan = 100_000.0
    from src.basel31.rules import loan_split_rwa, whole_loan_rw
    pricing = pd.DataFrame({
        "ltv": ltvs,
        "rw_crr": crr_rwa(loan, loan / ltvs) / loan,
        "rw_b31_owner_occupied": loan_split_rwa(loan, loan / ltvs) / loan,
        "rw_b31_portfolio_landlord": whole_loan_rw(ltvs),
    })
    for c in ("crr", "b31_owner_occupied", "b31_portfolio_landlord"):
        pricing[f"cet1_per_100k_{c}"] = pricing[f"rw_{c}"] * loan * 0.14

    # Control: totals by segment must equal the loan-level sum.
    assert abs(t.rwa_b31.sum() - mort_b31) < 1 and abs(t.rwa_crr.sum() - mort_crr) < 1

    headline = {
        "loans": int(len(t)), "balance": float(seg.loc["Total", "balance"]),
        "rwa_crr": float(mort_crr), "rwa_b31": float(mort_b31),
        "rw_crr": float(mort_crr / seg.loc["Total", "balance"]), "rw_b31": float(mort_b31 / seg.loc["Total", "balance"]),
        "cet1_crr": float(ratio_crr), "cet1_b31": float(ratio_b31),
        "cet1_change_bps": float((ratio_b31 - ratio_crr) * 1e4),
        "capital_released_at_same_ratio": float((mort_crr - mort_b31) * ratio_crr),
        "irb_rwa_crr": float(irb_now), "irb_rwa_b31": float(irb_b31),
        "floor_first_binds": int(floor.loc[floor.floor_binds, "year"].min()) if floor.floor_binds.any() else None,
        "floor_add_on_2030": float(floor.loc[floor.year == 2030, "add_on"].iloc[0]),
        "share_above_break_even": float(t.loc[(t.segment != "BTL_PORTFOLIO_LANDLORD") & (t.ltv_b31 > 0.75625), "balance"].sum()
                                        / t.loc[t.segment != "BTL_PORTFOLIO_LANDLORD", "balance"].sum()),
        "portfolio_landlord_above_60": float(t.loc[(t.segment == "BTL_PORTFOLIO_LANDLORD") & (t.ltv_b31 > 0.60), "balance"].sum()
                                             / t.loc[t.segment == "BTL_PORTFOLIO_LANDLORD", "balance"].sum()),
        "balance_where_weight_rises": float(t.loc[t.rwa_b31 > t.rwa_crr, "balance"].sum() / t.balance.sum()),
        "stress": stress.to_dict("records"), "floor": floor.to_dict("records"),
        "segments": {k: {"rw_crr": float(v.rw_crr), "rw_b31": float(v.rw_b31), "chg": float(v.rwa_change_pct)}
                     for k, v in seg.iterrows()},
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "headline.json").write_text(json.dumps(headline, indent=2))

    with pd.ExcelWriter(OUT / "basel31_mortgage_impact.xlsx", engine="openpyxl") as xw:
        for name, df in [("Capital", capital), ("By_segment", seg.reset_index()), ("By_LTV_band", band),
                         ("Output_floor", floor), ("House_price_stress", stress), ("Capital_per_100k", pricing),
                         ("Loan_sample", t.head(500).drop(columns=["segment_name"]))]:
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(max(12, max(len(str(c.value or "")) for c in col) + 2), 40)
            ws.freeze_panes = "A2"
            for j, col_name in enumerate(df.columns, start=1):
                n = str(col_name).lower()
                for cell in list(ws.columns)[j - 1][1:]:
                    if not isinstance(cell.value, (int, float)) or isinstance(cell.value, bool):
                        continue
                    label = str(ws.cell(cell.row, 1).value).lower() if name == "Capital" else n
                    if any(k in label for k in ("ratio", "risk weight", "rw_", "pct", "floor", "shock", "ltv", "lgd")) and "amount" not in label:
                        cell.number_format = "0.0%"
                    elif label in ("pd",):
                        cell.number_format = "0.00%"
                    elif label not in ("year", "orig_year", "loans", "loans_revalued_b31"):
                        cell.number_format = "#,##0"

    charts(seg, band, floor, stress)
    print(capital.to_string(index=False), "\n")
    print(seg[["balance", "rw_crr", "rw_b31", "rwa_change_pct"]].round(3).to_string(), "\n")
    print(floor.round(3).to_string(index=False), "\n")
    print(stress.round(4).to_string(index=False), "\n")
    print(pricing.round(3).to_string(index=False))
    return t, seg, band, capital, floor, stress, pricing, headline


def charts(seg, band, floor, stress):
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e9ed", "axes.axisbelow": True})
    navy, teal, grey, red = "#1f3a5f", "#2a9d8f", "#9aa5b1", "#c8553d"
    pct = lambda v, _: f"{v:.0%}"

    def finish(fig, ax, title, name, ncol=2):
        # Title on top, legend on its own line under the title, so nothing covers the data.
        fig.suptitle(title, x=0.01, ha="left", weight="bold", fontsize=11.5)
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=ncol, borderaxespad=0.2)
        fig.tight_layout(rect=(0, 0, 1, 0.94)); fig.savefig(OUT / name, dpi=170); plt.close(fig)

    order = ["Owner-occupied", "Buy-to-let, small landlord", "Buy-to-let, portfolio landlord"]
    fig, ax = plt.subplots(figsize=(7.2, 4))
    names = order + ["Whole book"]
    a = [seg.loc[n, "rw_crr"] for n in order] + [seg.loc["Total", "rw_crr"]]
    b = [seg.loc[n, "rw_b31"] for n in order] + [seg.loc["Total", "rw_b31"]]
    x = np.arange(len(names))
    ax.bar(x - 0.2, a, 0.38, color=grey, label="UK CRR (to 31 Dec 2026)")
    ax.bar(x + 0.2, b, 0.38, color=navy, label="Basel 3.1 (from 1 Jan 2027)")
    for xi, (u, v) in enumerate(zip(a, b)):
        ax.text(xi - 0.2, u + 0.006, f"{u:.1%}", ha="center", fontsize=9)
        ax.text(xi + 0.2, v + 0.006, f"{v:.1%}", ha="center", fontsize=9, weight="bold")
    ax.set_xticks(x, ["Owner-occupied", "Buy-to-let,\nsmall landlord", "Buy-to-let,\nportfolio landlord", "Whole book"])
    ax.yaxis.set_major_formatter(pct); ax.set_ylim(0, 0.45); ax.set_ylabel("Average risk weight")
    finish(fig, ax, "Average risk weight by borrower type", "chart_risk_weight_by_segment.png")

    fig, ax = plt.subplots(figsize=(7.2, 4))
    d = band.groupby("ltv_band", observed=True)[["rwa_crr", "balance"]].sum()
    ax.plot(d.index.astype(str), d.rwa_crr / d.balance, marker="s", ls="--", color=grey, label="UK CRR, all loans")
    for name, color in [("Owner-occupied", navy), ("Buy-to-let, portfolio landlord", teal)]:
        dd = band[band.segment_name == name]
        ax.plot(dd.ltv_band.astype(str), dd.rw_b31, marker="o", color=color, label=f"Basel 3.1, {name.lower()}")
    ax.yaxis.set_major_formatter(pct); ax.set_ylim(0.15, 0.55); ax.set_xlabel("Loan-to-value band"); ax.set_ylabel("Risk weight")
    finish(fig, ax, "Risk weight by loan-to-value", "chart_risk_weight_by_ltv.png", ncol=1)

    fig, ax = plt.subplots(figsize=(7.2, 4))
    yrs = floor.year.astype(str)
    ax.bar(yrs, floor.irb_rwa / 1e6, 0.55, color=grey, label="Modelled (IRB) RWA")
    ax.bar(yrs, floor.add_on / 1e6, 0.55, bottom=floor.irb_rwa / 1e6, color=red, label="Added by the output floor")
    for i, r in floor.iterrows():
        ax.text(i, r.reported_rwa / 1e6 + 10, f"£{r.reported_rwa/1e6:,.0f}m", ha="center", weight="bold")
        ax.text(i, r.irb_rwa / 2e6, f"floor\n{r.floor:.1%}", ha="center", va="center", color="white", fontsize=9)
    ax.set_ylabel("Mortgage RWA, £m"); ax.set_ylim(0, floor.reported_rwa.max() / 1e6 * 1.15)
    finish(fig, ax, "If the book were on internal models: the output floor phases in", "chart_output_floor.png")

    fig, ax = plt.subplots(figsize=(7.2, 4))
    lab = [f"{s:.0%}" if s else "No change" for s in stress.house_price_shock]
    ax.plot(lab, stress.cet1_crr, marker="s", ls="--", color=grey, label="UK CRR")
    ax.plot(lab, stress.cet1_b31, marker="o", color=navy, label="Basel 3.1")
    for i, (u, v) in enumerate(zip(stress.cet1_crr, stress.cet1_b31)):
        ax.annotate(f"{v:.1%}", (i, v), textcoords="offset points", xytext=(0, 8 if v >= u else -14), ha="center", fontsize=9, color=navy, weight="bold")
        ax.annotate(f"{u:.1%}", (i, u), textcoords="offset points", xytext=(0, -14 if v >= u else 8), ha="center", fontsize=9, color="#6b7682")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}"); ax.set_ylim(0.13, 0.19)
    ax.set_xlabel("Fall in house prices"); ax.set_ylabel("CET1 ratio")
    finish(fig, ax, "CET1 ratio under falling house prices", "chart_house_price_stress.png")


if __name__ == "__main__":
    main()
