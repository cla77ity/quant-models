# 36 · Model 25 without bias and with 1m triggers

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Model 25 without the 4H filter (both sides every day) and with entries from 1m triggers.

## Result
No bias: 592 trades, +0.11R at 2R (t 1.9), every year positive; 1m triggers −0.22…−0.24R with any exit. The "no 4H filter" control is in [25-ote-impulse](../25-ote-impulse).

## Run
```
python models/36-ote-neutral-1m/model.py
```
