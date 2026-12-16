"""Write the one-page memo to the Chief Risk Officer from the model's own output."""
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image

OUT = Path(__file__).parent / "output"
h = json.loads((OUT / "headline.json").read_text())
m = lambda x: f"£{x/1e6:,.0f}m"
p = lambda x, d=1: f"{x*100:.{d}f}%"
seg = h["segments"]
st = {round(r["house_price_shock"], 2): r for r in h["stress"]}
fl = {r["year"]: r for r in h["floor"]}

body = ParagraphStyle("b", fontName="Helvetica", fontSize=9.6, leading=13.2, spaceAfter=5)
head = ParagraphStyle("h", parent=body, fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=5, spaceAfter=3, textColor=colors.HexColor("#1f3a5f"))
title = ParagraphStyle("t", parent=body, fontName="Helvetica-Bold", fontSize=14, leading=18, spaceAfter=2)
small = ParagraphStyle("s", parent=body, fontSize=8, leading=10.5, textColor=colors.HexColor("#555555"))

doc = SimpleDocTemplate(str(OUT / "CRO_memo_Basel31_mortgage_impact.pdf"), pagesize=A4,
                        leftMargin=18*mm, rightMargin=18*mm, topMargin=14*mm, bottomMargin=12*mm,
                        title="Basel 3.1: impact on the mortgage book", author="Shukurullo Nurmatov")
S = []
S.append(Paragraph("Basel 3.1: what 1 January 2027 does to our mortgage capital", title))
S.append(Paragraph("To: Chief Risk Officer, Calder Bank plc (fictional) &nbsp;|&nbsp; From: Risk Analytics &nbsp;|&nbsp; Position at 31 December 2026", small))
S.append(Paragraph("Summary", head))
S.append(Paragraph(
    f"Under the PRA's Basel 3.1 rules our {m(h['balance'])} mortgage book needs less capital overall. Mortgage RWA falls from "
    f"{m(h['rwa_crr'])} to {m(h['rwa_b31'])} and the average risk weight from {p(h['rw_crr'])} to {p(h['rw_b31'])}, which lifts the CET1 ratio "
    f"from {p(h['cet1_crr'])} to {p(h['cet1_b31'])} (+{h['cet1_change_bps']:.0f}bp) with other RWA held constant. "
    f"The gain is uneven, and the new valuation rule makes capital more sensitive to a sharp fall in house prices.", body))

rows = [["Borrower type", "Risk weight, UK CRR", "Risk weight, Basel 3.1", "Change in RWA"]]
for k in ("Owner-occupied", "Buy-to-let, small landlord", "Buy-to-let, portfolio landlord", "Total"):
    rows.append([k if k != "Total" else "Whole book", p(seg[k]["rw_crr"]), p(seg[k]["rw_b31"]), f"{seg[k]['chg']*100:+.0f}%"])
tb = Table(rows, colWidths=[62*mm, 36*mm, 38*mm, 30*mm])
tb.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black), ("LINEABOVE", (0, -1), (-1, -1), 0.4, colors.grey),
                        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
S += [tb, Spacer(1, 4)]

S.append(Paragraph("Three findings", head))
S.append(Paragraph(
    f"<b>1. Low loan-to-value lending wins; high loan-to-value lending loses.</b> Owner-occupied loans move from a flat 35% to 20% on the first 55% of "
    f"the property value and 75% on the rest. The two treatments cross at an LTV of 75.6%. {p(h['share_above_break_even'],0)} of our owner-occupied "
    f"and small-landlord balances sit above that point and now cost more capital.", body))
S.append(Paragraph(
    f"<b>2. Portfolio landlords are the one segment that gets worse.</b> Their loans take a single weight set by LTV, from 30% to 105%. "
    f"{p(h['portfolio_landlord_above_60'],0)} of this book is above 60% LTV, where the weight rises to 40% or 50%, so segment RWA goes up "
    f"{seg['Buy-to-let, portfolio landlord']['chg']*100:.0f}%.", body))
S.append(Paragraph(
    f"<b>3. Capital becomes cliff-edged in a housing downturn.</b> Property values are fixed at origination and marked down only when the market "
    f"falls by more than 10%. A 5% fall changes nothing. A 25% fall cuts the CET1 ratio to {p(st[-0.25]['cet1_b31'])}, "
    f"a drop of {(h['cet1_b31']-st[-0.25]['cet1_b31'])*1e4:.0f}bp, against {(h['cet1_crr']-st[-0.25]['cet1_crr'])*1e4:.0f}bp under the current rules.", body))
S.append(Image(str(OUT / "chart_house_price_stress.png"), width=112*mm, height=57.6*mm))

S.append(Paragraph("If we moved to internal models", head))
S.append(Paragraph(
    f"An IRB version of this book would carry modelled RWA of about {m(h['irb_rwa_b31'])} (a {p(h['irb_rwa_b31']/h['balance'])} risk weight). "
    f"The output floor would bind from day one: reported RWA would be {m(fl[2027]['reported_rwa'])} in 2027 at a 60% floor, rising to "
    f"{m(fl[2030]['reported_rwa'])} in 2030 at 72.5%. The floor would take back {p(fl[2030]['add_on']/(h['rwa_b31']-h['irb_rwa_b31']),0)} of the "
    f"modelling benefit, which weakens the case for an IRB application.", body))

S.append(Paragraph("Recommended actions", head))
S.append(Paragraph(
    "1. Reprice by LTV band before 1 January: sharpen pricing below 75% LTV, where capital per £100,000 lent falls by up to 43%, and add margin above 80%.<br/>"
    "2. Set an appetite limit for portfolio-landlord lending above 70% LTV, where the weight rises from 35% to 50%.<br/>"
    "3. Add a house-price trigger to the capital plan and ICAAP: hold a buffer for the step in RWA once the market is down more than 10%.<br/>"
    "4. Check the landlord data: the three-property limit counts let properties held with any lender and is tested at origination, and it decides which treatment applies.", body))
S.append(Paragraph(
    "Scope and limits: mortgage credit risk only, performing loans, drawn balances; synthetic loan tape of 18,000 loans; other RWA and CET1 capital held "
    "constant; no Pillar 2A offset; the output floor applies at whole-bank level across all risk types, so the IRB figures illustrate this portfolio alone. "
    "Rules: PRA PS1/26 and SS10/13 (January 2026 update). Model, tests and data: github.com/snurmatov/basel31-mortgage-capital", small))
doc.build(S)
print("memo written")
