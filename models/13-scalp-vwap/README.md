# 13 · Scalping: VWAP reversion — failed

**Markets:** NQ/ES (QQQ/SPY perps) · 1m · April–November 2026

> Before costs +0.66R (t 2.7), but the entire gain sits in trades with tiny stops: 1 bp of spread = 0.23R (median).
> CME 0.4 bp: +0.28R (t 1.2), CFD 0.6 bp: +0.08R, the second half of the period is negative, not robust.

Check on Dukascopy 1m NQ/ES 2023–2026: before costs NQ +0.04 / 0.00R, ES −0.03 / −0.04R; after CME 0.4 bp −0.04 to −0.14R per trade.

## Rules
VWAP and σ from 9:30 NY on 1m volume; signals 10:00–15:30. A minute closes outside the ±2σ band and the next one closes back inside →
entry against the excursion, stop beyond its extreme + 0.1 ATR(1m), target — VWAP at entry (≥ 1R), time exit after 60 min.

## Result (NQ/ES = QQQ/SPY perps, April–November 2026, 1,710 trades)
| | Mean R | t |
|---|---|---|
| before costs | +0.66R | 2.7 |
| CME 0.4 bp | +0.28R | 1.2 |
| **CFD 0.6 bp** | **+0.08R** | 0.4 |
| band ±2.5σ / ±1.5σ | −0.41R / 0.00R | — |
| exit after 30 min | −0.06R | — |
| *post hoc:* stop ≥ 6 bp only (costs ≤ 0.1R) | +0.09R before costs, +0.02R on CFD | — |

A random direction beats the model in 6% of runs — direction carries some information, but costs eat all of it.

## Common scalping rules (`qm/scalp.py`)
9:30–16:00 NY only, flat by 15:55; minimum hold 2 minutes (target not taken earlier, stop always active);
stop and target in the same minute = stop; one position per instrument, ≤ 10 trades a day; costs in bp of price → in R.

## Run
From the repository root: `python models/13-scalp-vwap/model.py`

_Research, not investment advice._
