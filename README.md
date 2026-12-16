# Basel 3.1 capital calculator for a UK mortgage book

On 1 January 2027 the PRA's Basel 3.1 rules replace the flat 35% risk weight on UK residential mortgages with weights that depend on loan-to-value and on who the borrower is. This project runs one loan tape through the old and the new rules and answers the question a Chief Risk Officer would ask: what happens to our capital, which lending gains or loses, and what should we do about it?

The bank ("Calder Bank plc") and its 18,000 loans are fictional and the data is synthetic. The rules are real: PRA PS1/26 and SS10/13 (January 2026 update).

## Results

| Measure | UK CRR (to 31 Dec 2026) | Basel 3.1 (from 1 Jan 2027) |
|---|---|---|
| Mortgage book | £2,847m | £2,847m |
| Mortgage RWA | £1,000m | £808m |
| Average risk weight | 35.1% | 28.4% |
| CET1 ratio (other RWA held constant) | 16.0% | 18.0% |

1. **The book gains overall, but unevenly.** Owner-occupied RWA falls 23% and small-landlord RWA 29%. Portfolio-landlord RWA rises 6%.
2. **The break-even is 75.6% LTV.** Below it, loan splitting (20% on the first 55% of the property value, 75% on the rest) beats the old 35%. Above it, the loan costs more capital. 17% of owner-occupied and small-landlord balances sit above that line.
3. **Capital becomes cliff-edged in a downturn.** Basel 3.1 fixes the property value at origination and marks it down only when the market falls by more than 10%. A 5% fall changes nothing; a 25% fall costs 247bp of CET1, against 58bp under the current rules.
4. **The output floor would bind from day one on an IRB version of this book.** Modelled RWA of £448m becomes £485m in 2027 (60% floor) and £586m in 2030 (72.5% floor), taking back 38% of the modelling benefit.

The one-page memo to the CRO is in [`output/CRO_memo_Basel31_mortgage_impact.pdf`](output/CRO_memo_Basel31_mortgage_impact.pdf).

![Risk weight by borrower type](output/chart_risk_weight_by_segment.png)
![CET1 under falling house prices](output/chart_house_price_stress.png)
![Output floor](output/chart_output_floor.png)

## What the model does

| File | Purpose |
|---|---|
| `src/basel31/rules.py` | Risk weights under the UK CRR (35% up to 80% LTV, 75% above) and Basel 3.1: loan splitting for owner-occupiers and individuals within the three-property limit; the whole-loan table (30% to 105%, with the PRA's 40% and 50% bands) for portfolio landlords; senior charges held by another lender; the valuation rule (origination value, five-year backstop, markdown after a fall of more than 10%) |
| `src/basel31/irb.py` | The Basel IRB formula for residential mortgages with the PRA input floors (PD 0.10%, LGD 5%) and the output floor phase-in: 60%, 65%, 70%, 72.5% |
| `generate_data.py` | Synthetic loan tape: borrower type, origination year, value and LTV, repayment type, second charges, model PD and LGD |
| `run_analysis.py` | Capital impact, segment and LTV-band analysis, output floor, house-price stress, capital per £100,000 lent; writes the Excel pack and charts |
| `make_memo.py` | Builds the CRO memo from the model's own output, so the text can never disagree with the numbers |
| `tests/test_basel31.py` | 10 tests |

## How I know the numbers are right

The loan-splitting code reproduces the PRA's own worked examples in SS10/13, paragraph 5.13: an £80,000 loan on a £100,000 home gives RWA of £29,750 (37.19%), and a £10,000 senior charge held by another firm gives £27,750 (39.64%). Other tests cover the whole-loan table and its band edges, the 75.6% break-even, the valuation rule, the IRB formula with its input floors, the output floor and an end-to-end run.

## How to run

```
pip install -r requirements.txt
python generate_data.py    # rebuilds the synthetic loan tape (already committed)
python run_analysis.py     # prints the results; writes output/
python make_memo.py        # writes the CRO memo
python -m pytest -q        # 10 tests
```

## Limits

- Mortgage credit risk only: performing loans and drawn balances. Mortgage offers in the pipeline, defaulted loans and the currency-mismatch multiplier are out of scope.
- Other RWA and CET1 capital are held constant, and no Pillar 2A offset is modelled, so the CET1 change isolates the mortgage rules.
- The output floor applies to the whole bank across all risk types. The IRB section shows this portfolio alone, with synthetic PD and LGD estimates.
- Under the CRR run, property values are indexed to the market, as most UK lenders do. The house price index is illustrative, not ONS data.

## Author

Shukurullo Nurmatov, MSc Finance and Investment, Durham University. [LinkedIn](https://www.linkedin.com/in/nurmatov-shukurullo) · [GitHub](https://github.com/snurmatov)
