# 06 · OTE + trend — failed

**Markets:** NQ/ES · 5m · 2026

> 20 predefined variants (trend 15m…daily × entry level) — all within ±0.1R, none significant.

## Result: mean R (t, trades)
| Trend \ entry | 0.62 | 0.705 | 0.79 | PD-array CE |
|---|---|---|---|---|
| 15m SMA50 | +0.08 (1.3, 775) | −0.02 | −0.02 | +0.03 (95) |
| 1h SMA50 | +0.02 | −0.04 | −0.01 | 0.00 (65) |
| 4h SMA50 | +0.02 | 0.00 | +0.02 | −0.10 (45) |
| daily SMA20 | −0.04 | −0.02 | −0.03 | −0.18 (52) |
| 1h + daily | −0.06 | **−0.01 (403)** | −0.04 | −0.03 (38) |

At 400 trades the result converges to zero: the "positive" results on 15–50 trades in earlier tests were small-sample noise.

## Run
From the repository root: `python models/06-ote-trend/model.py` — all 20 variants in one engine pass.

_Research, not investment advice._
