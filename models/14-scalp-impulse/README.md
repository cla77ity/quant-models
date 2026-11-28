# 14 · Scalping: impulse minute — fade / follow — failed

**Markets:** NQ/ES (QQQ/SPY perps) · 1m · April–November 2026

> Both hypotheses — overreaction and continuation — are near zero BEFORE costs. After costs "fade the impulse" loses 3.25R per trade:
> the stop beyond the minute's extreme is so tight that 1 bp of spread costs 3.15R.

## Rules
Minute ≥ 3 ATR(1m) with a body ≥ 70%, 9:45–15:30 NY. FADE: stop beyond the extreme + 0.25 ATR; FOLLOW: stop beyond the candle midpoint − 0.1 ATR.
Target 1.5R, time exit after 15 min.

## Result (≈ 1,950 trades per variant)
| | Before costs | CFD 0.6 bp | 1 bp in R |
|---|---|---|---|
| fade the impulse | −0.03R | −3.25R | 3.15R |
| follow the impulse | −0.07R (t −2.7) | −0.56R | 0.58R |

All parameter shifts (2 / 4 ATR, 1R target, 30 min) are equally negative.

## Common scalping rules (`qm/scalp.py`)
9:30–16:00 NY only, flat by 15:55; minimum hold 2 minutes (target not taken earlier, stop always active);
stop and target in the same minute = stop; one position per instrument, ≤ 10 trades a day; costs in bp of price → in R.

## Run
From the repository root: `python models/14-scalp-impulse/model.py`

_Research, not investment advice._
