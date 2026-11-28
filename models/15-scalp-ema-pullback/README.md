# 15 · Scalping: EMA pullback with the trend — failed

**Markets:** NQ/ES (QQQ/SPY perps) · 1m · April–November 2026

> The textbook scalp: EMA20/50 trend on 5m, pullback to the 1m EMA20. Before costs +0.02R (4,313 trades) —
> that is zero; CFD −0.23R, a random direction is no worse than the model in 92% of runs.

## Rules
Trend: EMA20 > EMA50 on closed 5m candles. The previous minute touched the 1m EMA20, the current one closed above its high and
above the EMA → long (short mirrored). Stop beyond the two candles' extreme − 0.1 ATR, target 1.5R, time exit after 30 min, 9:45–15:30.

## Result
| | Mean R | t |
|---|---|---|
| before costs | +0.02R | 1.0 |
| CME 0.4 bp | −0.14R | −7.8 |
| CFD 0.6 bp | −0.23R | −11.8 |
| EMA9 / EMA50 / 2R target / 15 min | −0.21…−0.25R | — |

## Common scalping rules (`qm/scalp.py`)
9:30–16:00 NY only, flat by 15:55; minimum hold 2 minutes (target not taken earlier, stop always active);
stop and target in the same minute = stop; one position per instrument, ≤ 10 trades a day; costs in bp of price → in R.

## Run
From the repository root: `python models/15-scalp-ema-pullback/model.py`

_Research, not investment advice._
