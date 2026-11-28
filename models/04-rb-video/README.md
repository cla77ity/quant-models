# 04 · RB entry model (RBV) — failed

**Markets:** NQ/ES · 5m · 2026; BTC/ETH 2019–2026

> On NQ/ES it beats random entries (p ≈ 0.05), but fails on BTC/ETH (3,000+ trades) — most likely 7 lucky months.

Check on Dukascopy 1m NQ/ES 2023–2026 (`duka_check.py`): 1,060 trades, −0.16R per trade (t −2.8), random entries are no worse.

## Rules
First the wave (4-hour swing with the trend, ≥ 3 ATR) and a Fibonacci on it, then on the pullback a 5m RB: wick inside OTE ≥ 0.62, RB open in
discount, context, confirming close. Limit at the RB open for 3 candles, stop beyond the wick, 5R, break-even after the internal high.

## Result
| | Trades | Mean R | t |
|---|---|---|---|
| NQ/ES full period | 148 | +0.29R | 1.5 |
| after the rules were frozen (forward test) | 16 | +1.04R | 1.5 |
| all filled entries, no filters | 312 | −0.02R | −0.2 |
| BTC, 2019–2026 | 1594 | −0.60R (−0.07R before costs) | −12.2 |
| ETH, 2019–2026 | 1591 | −0.43R (−0.03R before costs) | −8.6 |

Random entries beat the model in 5% of runs; 13 of 14 parameter shifts are positive; losing streaks up to 17 are normal.

## Run
From the repository root: `python models/04-rb-video/model.py` (`--crypto` for BTC/ETH)

_Research, not investment advice._
