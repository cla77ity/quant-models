# 40 · VWAP and volume-profile scalping rules — failed

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
V1–V3: ±1σ rotation, ±2σ extremes, band flip; P1–P4: rotation inside the VA, re-acceptance into the VA, breakout + retest, failed auction. Partial target + break-even.

## Result
All ≤ 0 (2025–26): V1 −0.11R (t −3.2, 31 a week), V2 −0.14R, V3 −0.10R, P1 −0.04R, P2 −0.05R, P3 −0.13R, P4 +0.03R.

## Run
```
python models/40-vwap-vp-videos/model.py
```
