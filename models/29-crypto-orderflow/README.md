# 29 · Crypto orderflow scalps: delta flip, large prints — failed

**Markets:** BTC, ETH · Binance aggTrades · 12.2025–11.2026

## Idea
Footprint built from the trade tape: delta flip, large prints (≥ $100K / $50K), sweep + delta divergence. `--wide` — wide stops.

## Result
Signals beat their controls (+0.1R and +0.2…+0.37R), but gross ≈ 0…+0.1R against 0.5–0.6R of fees; wide stops −0.1R.

## Run
```
python models/29-crypto-orderflow/model.py
```
