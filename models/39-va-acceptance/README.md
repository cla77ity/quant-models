# 39 · Value area acceptance — failed

**Market:** NQ · 1m (Dukascopy NAS100) · 2023–2026 · entries 9:35–11:00 NY

## Rules (long; short mirrored at the VAL)
| | |
|---|---|
| Levels | prior regular-session profile 9:30–16:00, 5-point bins, 70% value area → VAH / VAL |
| Signal | two consecutive 5m closes above the VAH |
| Filter | delta of the signal minute in the trade direction (proxy: volume × (2·(c − l)/(h − l) − 1)) |
| Stop | low of the last 10 minutes − 0.1·ATR(1m), at least 0.02% of price |
| Exit | 2R target or time exit at 11:30; one trade per side per day |

## Result · 2025–2026 · Dukascopy CFD data (original test)
| Costs | Trades | Per week | WR | EV | PF | Sharpe | Max DD |
|---|---|---|---|---|---|---|---|
| before costs | 208 | 2.1 | 46% | +0.18R | — | — | — |
| CME futures (0.4 bp) | 208 | 2.1 | 46% | **+0.17R** | 1.32 | **1.32** | −13.2R |
| CFD (1.0 bp) | 208 | 2.1 | 46% | +0.14R | 1.26 | 1.09 | −14.2R |

Longs +0.10R (109), shorts +0.24R (99). 2023–2024: the same +0.17R per trade (CME, 190 trades).
On ES the same rule is negative in 2025–2026, so the model is NQ-only. Delta is a proxy from 1m bars, not the CME tape.


## Re-run on CME futures (Databento), 2025–2026
CME costs: **0.00R** per trade, PF 0.99, 229 trades (CFD costs −0.03R). 2023–2024 on CME: +0.17R.
With the real CME tape delta (NQ, 2026, 9:30–11:00) instead of the proxy: −0.03R on 91 trades. The edge above came from the Dukascopy proxy volume and did not survive real exchange volume.

## Run
```
python models/39-va-acceptance/model.py
```
