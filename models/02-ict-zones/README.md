# 02 · ICT zones: RB / OB / FVG, key opens — failed

**Markets:** NQ/ES (QQQ/SPY perps) + 10 stocks · 5–15m · 2026

> Mechanical zone entries lose money. "RB CE with the trend +0.20R" turned out to be an artifact: when one candle touched both the entry and the stop,
> the backtest counted "no trade", while a live limit order fills on the way to the stop. With the correct order: **−0.39R** (635 trades).

## Scripts
- `model.py` — first touches of RB / OB / FVG, sweep + reclaim of the 00:00 / 09:30 / 10:00 opens, entries at the zone edge and on the return.

## Fix (2026-11-15)
The fill order for limit entries (CE, retest of an open) is fixed in `model.py`: fill first, then the stop within the same candle.
RB CE with the trend: was +0.20R (t 2.4) → now **−0.39R** (t −7.5). Open retests are negative too (−0.06…−0.25R).
The table below shows the original numbers with the bug, kept for comparison.

## Result (original, with the fill-order bug)
| | NQ/ES | Stocks |
|---|---|---|
| RB / OB / FVG — all touches | −0.18…−0.29R | — |
| FVG against the trend | −0.50R | — |
| RB, entry at the edge | −0.27R | −0.16R |
| **RB, CE entry with the trend** | **+0.20R** (t 2.4) | **+0.24R** (t 3.1) |
| 10:00 reclaim, 10:00–12:00 | +0.73R (n 49) | −0.10R |

RB CE with the trend was positive on 11 of 12 instruments and in both halves of the period. All 54 edge-entry variants were negative.
A 5-week forward check gave +0.19R on 56 trades, matching the (buggy) backtest.

_Research, not investment advice._
