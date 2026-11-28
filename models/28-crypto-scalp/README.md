# 28 · Intraday models 13 / 25 / 27 on crypto — failed

**Markets:** BTC, ETH · Binance USDT-M 1m · 2023–2026

## Idea
Port of the NQ/ES scalping models to BTC/ETH in the 8:30–11:30 NY window.

## Result
All negative even before fees; model 27A has a ~$33 stop on BTC, so 5 bp of fees ≈ 1R.

## Run
```
python models/28-crypto-scalp/model.py
```
