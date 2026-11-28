# 37 · Session bias study — failed

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Biases known by 9:29 NY (4H / 1D / 1H / 15M structure, anti-4H, fade yesterday, overnight PDL/PDH sweep, close vs prior POC) against the NY AM and full-day move.

## Result
All ≈ coin flip: hit rate 45–53%, NY AM ±3 bp against ~50 bp moves, |t| < 1.3 in both periods and on both instruments.

## Run
```
python models/37-session-bias/model.py
```
