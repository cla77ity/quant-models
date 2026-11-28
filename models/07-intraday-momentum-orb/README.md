# 07 · Intraday momentum & opening range breakout — failed

**Markets:** NQ/ES (+IWM, DIA) · 1h 2023–2026, 5m 2026

> Last-half-hour momentum (Gao et al. 2018) disappeared after publication; ORB is no different from a random direction.

## Result
| | Trades | Mean | t |
|---|---|---|---|
| momentum: first hour → 15:30–16:00, NQ+ES | 1444 | −1.2 bp | −1.8 |
| ORB-60, stop on the other side | 1406 | +0.02R | 0.8 |
| random direction, same stop | — | median +0.01R | — |
| ORB-5 per Zarattini & Aziz | 351 | −0.10R | −0.8 |

50k evaluation account (trailing $2,500, target $3,000): a strategy **without** an edge passes in 35–50% of attempts —
passing an evaluation proves nothing.

## Run
From the repository root: `python models/07-intraday-momentum-orb/model.py`

_Research, not investment advice._
