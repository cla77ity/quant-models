# 03 · RB + Fibonacci confluence — failed

**Markets:** NQ/ES + 10 stocks · 5m · 2026

> The OTE Fibonacci filter removes the worst entries, but there is no edge: ≈0R on NQ/ES, negative on stocks.

## Rules
5m RB (wick ≥ 50% of the candle and ≥ 0.5 ATR) in the context of liquidity / 15m OB-FVG / key opens; Fibonacci from the wick to the impulse extreme
≥ 2 ATR; limit at the RB open while it is inside OTE 0.62–0.79; stop beyond the wick, target 5R; ≤ 3 trades a day, stop after 2 losses.

## Result
Bot per spec on NQ/ES: about 0R (130–150 trades, t ≈ 0); without the Fibonacci filter −0.20R; target "to the liquidity pool" −0.6R; stocks −0.15R.

## Run
From the repository root: `python models/03-rb-fib/model.py`

_Research, not investment advice._
