# 08 · FX trend + carry — failed

**Markets:** 9 USD pairs + gold · daily · 2004–2026

> On a retail account trend + carry returns −1.1% a year: broker swaps eat everything; trend works as crisis insurance.

## Rules
Trend — mean sign of 1/3/12-month returns; carry — long the 3 highest-yielding currencies, short the 3 lowest against USD;
volatility sizing, portfolio at 10% annual volatility, weekly rebalance, spread 1–5 bp, swap markup 1%/year.

## Result
| | Per year | Sharpe | Drawdown |
|---|---|---|---|
| trend | −3.6% | −0.27 | −63% |
| carry | +0.1% | 0.06 | −41% |
| trend + carry | −1.1% | −0.05 | −41% |
| gold, buy and hold | +9.2% | 0.58 | −47% |

Crises: trend 2008 +12%, 2022 +17%; carry 2008 −16%, 2020 −12%. Report: `results/step9_report.html`.

## Run
From the repository root: `python models/08-fx-trend-carry/model.py`

_Research, not investment advice._
