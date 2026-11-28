# 35 · Model 25 exit study

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Model 25 entries with different exits: break-even, trailing (5m swings, 2·ATR, steps), partial targets by R and by liquidity; confluence-based risk.

## Result
Chosen exit: break-even at +1.5R, trail 2·ATR(5m), target 4R — used in [25-ote-impulse](../25-ote-impulse). Partial targets ≈ base or worse.

## Run
```
python models/35-ote25-exits/model.py
```
