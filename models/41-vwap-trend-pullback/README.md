# 41 · VWAP trend pullback — failed

**Markets:** NQ, ES · 1m (Dukascopy NAS100 / US500) · 2023–2026 · entries 9:45–13:00 NY

## Rules (long; short mirrored)
| | |
|---|---|
| VWAP | from 9:30 NY, ±1σ / ±2σ bands (volume-weighted σ of the typical price) |
| Context | 4-day composite profile (4 prior regular sessions, 70% VA): open above the VAH → longs only, below the VAL → shorts only, inside → no trades |
| State | two consecutive 5m closes above +1σ → uptrend; two inside ±1σ → rotation |
| Signal | in an uptrend a minute pierces +1σ and closes above it |
| Stop | signal-minute low − 0.1·ATR(1m), at least 0.02% of price |
| Exit | target +2σ, but no closer than 1.5R; time exit at 15:00; one open trade at a time |

## Result · 2025–2026 · Dukascopy CFD data (original test)
| Costs | Trades | Per week | WR | EV | PF | Sharpe | Max DD |
|---|---|---|---|---|---|---|---|
| before costs | 560 | 5.7 | 34% | +0.16R | — | — | — |
| CME futures (0.4 bp) | 560 | 5.7 | 34% | **+0.08R** | 1.11 | **0.64** | −34.3R |
| CFD (1.0 bp) | 560 | 5.7 | 34% | −0.05R | 0.94 | −0.39 | −72.9R |

NQ +0.09R, ES +0.07R (CME). 2023–2024: +0.12R on CME, −0.02R on CFD.
The median stop is ~11 NQ points, so the model only works at exchange-level costs.


## Re-run on CME futures (Databento), 2025–2026
CME costs: **+0.01R** per trade, PF 1.02, 633 trades (NQ +0.10R, ES −0.08R); CFD costs −0.12R.
VWAP and the 4-day profile use volume; on real exchange volume the edge disappears.

## Run
```
python models/41-vwap-trend-pullback/model.py
```
