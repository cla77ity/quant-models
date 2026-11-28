# 26 · OTE 0.618 impulse on 1m — failed

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Model 25 on 1m: 1m impulse within a 60-bar window, CE within 0.15·ATR(1m) of 0.618.

## Result
307 trades, −0.07R at 2R; NQ +0.04R, ES −0.18R; all variants ≈ 0 or negative.

## Run
```
python models/26-ote-impulse-conf-1m/model.py
```
