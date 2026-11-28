# 39 · VWAP, volume profile and delta: five setups

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
S1 VWAP ±2σ reversion, S2 VA-edge fade, S3 VWAP trend pullback, S4 value area acceptance, S5 naked-POC magnet; each with a delta variant.

## Result
S1 −0.13 / −0.03R, S2 ≈ 0, S3 −0.1R, S5 mixed. S4 on NQ with delta +0.17R in every year — published as [39-va-acceptance](../39-va-acceptance).

## Run
```
python models/39-vwap-profile/model.py
```
