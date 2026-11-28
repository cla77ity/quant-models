# 42 · VWAP trend pullback on crypto — failed

**Markets:** BTC, ETH · Binance USDT-M 1m · 2023–2026

## Idea
Model 41 on crypto: daily VWAP from 00:00 UTC, 4-day UTC composite, real Binance delta; NY and full-day windows. `MINSTOP=0.003` — wide stops only.

## Result
Before fees +0.19 / +0.21R with the filter, but the stop is ~15 bp and 6–9 bp of fees = −0.4…−0.6R → negative; with wide stops ~1 trade a week, sign flips between periods.

## Run
```
python models/42-orochi-vwap-btc/model.py
```
