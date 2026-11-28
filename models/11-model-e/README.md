# 11 · Model E: risk parity + SMA200

**Markets:** 7 indices (US500, US100, US30, US2000, GER40, JP225, UK100) + gold + silver · 1D · 2007–2026

## Rules
Risk parity across 9 markets, a market below its SMA200 = 0; equities and metals get equal risk budgets. Volatility target 10% a year,
daily check, 60-day covariance, 25% no-trade band against small rebalances, long only. Development 2007–2016, validation 2017–2026.

## Result · 2025–2026
| Costs | Sharpe | WR (monthly) | EV (monthly) | Max DD | CAGR |
|---|---|---|---|---|---|
| futures / ETF | **1.18** | 70% | +1.18% | −13.9% | +14.5% |
| CFD, 2.5%/yr markup | 1.03 | 65% | +1.02% | −15.0% | +12.4% |
| CFD, measured retail-broker swaps (7–12%/yr) | 0.86 | 65% | +0.85% | −15.8% | +10.1% |

2007–2026: Sharpe 0.56 on futures, 0.37 on CFD at 2.5%, 0.16 on measured swaps — the holding cost decides the outcome.

## Run
```
python models/11-model-e/model_e.py
```
Prints the development and validation periods, VaR / CVaR and Monte Carlo drawdowns.
