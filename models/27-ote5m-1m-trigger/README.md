# 27 · OTE 5m + 1m entry trigger, RR ≥ 3 — failed

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Model 25 base + a 1m entry trigger: A — 1m OB/RB in 0.618–0.705 with a resting limit, B — touch of 0.618 → 1m MSS → OB/RB.

## Result
A: 206 trades, fixed 3R −0.06R; target "liquidity ≥ 3R" +0.60R (t 2.0), but the median target is 7.5R and NQ without its top 3 trades is −0.15R. B: 34 trades, −0.5R.

## Run
```
python models/27-ote5m-1m-trigger/model.py
```
