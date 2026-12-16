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
GH = '<link href="https://github.com/snurmatov/basel31-mortgage-capital" color="#1155cc"><u>github.com/snurmatov/basel31-mortgage-capital</u></link>'
S.append(Paragraph("Basel 3.1: what 1 January 2027 does to our mortgage capital", title))
S.append(Paragraph("To: Chief Risk Officer, Calder Bank plc (fictional bank, synthetic data) &nbsp;|&nbsp; From: Shukurullo Nurmatov &nbsp;|&nbsp; Position at 31 December 2026", small))
S.append(Paragraph("Where we land", head))
S.append(Paragraph(
    f"I ran our {m(h['balance'])} mortgage book through the PRA's Basel 3.1 rules. Mortgage RWA falls from {m(h['rwa_crr'])} to {m(h['rwa_b31'])} "
    f"and the average risk weight from {p(h['rw_crr'])} to {p(h['rw_b31'])}. With other RWA held constant, the CET1 ratio rises from "
    f"{p(h['cet1_crr'])} to {p(h['cet1_b31'])}, a gain of {h['cet1_change_bps']:.0f}bp. That headline hides two problems, set out below.", body))

rows = [["Borrower type", "Risk weight, UK CRR", "Risk weight, Basel 3.1", "Change in RWA"]]
for k in ("Owner-occupied", "Buy-to-let, small landlord", "Buy-to-let, portfolio landlord", "Total"):
    rows.append([k if k != "Total" else "Whole book", p(seg[k]["rw_crr"]), p(seg[k]["rw_b31"]), f"{seg[k]['chg']*100:+.0f}%"])
tb = Table(rows, colWidths=[62*mm, 36*mm, 38*mm, 30*mm])
tb.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black), ("LINEABOVE", (0, -1), (-1, -1), 0.4, colors.grey),
                        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
S += [tb, Spacer(1, 4)]

S.append(Paragraph("Who gains and who loses", head))
S.append(Paragraph(
    f"Owner-occupied loans move from a flat 35% to 20% on the first 55% of the property value and 75% on the rest. The old and new treatments "
    f"cross at an LTV of 75.6%, so lending below that level needs less capital and lending above it needs more. "
    f"{p(h['share_above_break_even'],0)} of our owner-occupied and small-landlord balances sit above the line.", body))
S.append(Paragraph(
    f"Portfolio landlords are the only segment that gets worse. Their loans take a single weight set by LTV, between 30% and 105%, and "
    f"{p(h['portfolio_landlord_above_60'],0)} of that book is above 60% LTV, where the weight is 40% or 50%. Segment RWA rises "
    f"{seg['Buy-to-let, portfolio landlord']['chg']*100:.0f}%.", body))

S.append(Paragraph("The house-price cliff", head))
S.append(Paragraph(
    f"Basel 3.1 fixes the property value at origination and marks it down only when the market has fallen by more than 10%. A 5% fall therefore "
    f"leaves our capital untouched. A 25% fall takes the CET1 ratio to {p(st[-0.25]['cet1_b31'])}, a drop of "
    f"{(h['cet1_b31']-st[-0.25]['cet1_b31'])*1e4:.0f}bp; under the current rules the same fall costs {(h['cet1_crr']-st[-0.25]['cet1_crr'])*1e4:.0f}bp. "
    f"Our capital plan assumes a smooth response to house prices, and from January that assumption is wrong.", body))
S.append(Image(str(OUT / "chart_house_price_stress.png"), width=108*mm, height=55.5*mm))

S.append(Paragraph("Should we apply for internal models?", head))
S.append(Paragraph(
    f"On my estimates an IRB version of this book would carry modelled RWA of about {m(h['irb_rwa_b31'])}, a risk weight of {p(h['irb_rwa_b31']/h['balance'])}. "
    f"The output floor would bind from the first day: we would report {m(fl[2027]['reported_rwa'])} in 2027 under the 60% floor and "
    f"{m(fl[2030]['reported_rwa'])} in 2030 under the 72.5% floor. The floor takes back {p(fl[2030]['add_on']/(h['rwa_b31']-h['irb_rwa_b31']),0)} "
    f"of the benefit of modelling, which weakens the case for an application.", body))

S.append(Paragraph("What I recommend", head))
S.append(Paragraph(
    "Reprice by LTV band before 1 January. Capital per £100,000 lent falls by up to 43% below 75% LTV, which gives us room to sharpen rates there, "
    "while loans above 80% need more margin. Portfolio-landlord lending above 70% LTV should have an appetite limit, because its weight rises from "
    "35% to 50%. The capital plan and the ICAAP need a house-price trigger with a buffer for the step in RWA once the market is down more than 10%. "
    "We should also check the landlord data: the three-property limit counts let properties held with any lender and is tested at origination, "
    "and it decides which treatment a loan receives.", body))
S.append(Paragraph(
    "Scope: mortgage credit risk, performing loans and drawn balances, on a synthetic tape of 18,000 loans. Other RWA and CET1 capital are held constant "
    "and no Pillar 2A offset is modelled. The output floor applies to the whole bank across all risk types, so the IRB figures describe this portfolio alone. "
    f"Rules: PRA PS1/26 and SS10/13 (January 2026 update). Code, tests and data: {GH}", small))
doc.build(S)
print("memo written")
