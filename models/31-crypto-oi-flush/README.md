# 31 · Open-interest flush reversal — failed

**Markets:** BTC, ETH, SOL · Binance perps · 1h · 2021–2026

## Idea
A sharp drop in open interest (liquidations) → long the rebound; control — the same hours without an OI flush.

## Result
Beats the control by ~40 bp over 12 hours in both periods, but positive only in 2024–26 (t 2.2–2.7) and mostly from SOL; shorts fail.

## Run
```
python models/31-crypto-oi-flush/model.py
```
