# 05 · OTE top / bottom tick — failed

**Markets:** NQ/ES · 5m · 2026

> No different from a random trend-following entry with a 5R target. The "key open" and "London" hypotheses were left for forward testing.

## Rules
Trend wave ≥ 3 ATR → required 15m RB/OB/FVG CE near 0.62 / 0.705 / 0.79 + discount + one more confluence (second CE,
00:00/09:30/10:00 open, untaken lows); limit at the shallowest level, 5m trigger during 9:30–10:00; stop beyond the wave start;
5R, break-even after the internal high.

## Result
| | Trades | Mean R |
|---|---|---|
| bot | 95 | +0.03R (t 0.1) |
| random entries, same risk | — | random is no worse in 42% |
| Monte Carlo | — | 45% chance of a total ≤ 0 |
| same rules on 10 stocks | 147 | −0.17R |

Trade charts are written to `results/step6_report.html`.

## Run
From the repository root: `python models/05-ote-tick/model.py` (`--stocks` for 10 stocks).

_Research, not investment advice._
