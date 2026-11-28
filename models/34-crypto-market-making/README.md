# 34 · Crypto market making: touch-quote markout — failed

**Markets:** BTC, ETH, SOL, DOGE, ARB · Binance bookTicker + aggTrades · 8 days 2023–2024

## Idea
Does a limit order resting at the best quote make money: 10-second markout after the fill, front and back of the queue.

## Result
Front of the queue before fees: BTC −0.59 bp, ETH −0.58, SOL −0.14, DOGE +0.10, ARB +0.06; back of the queue −1.2…−1.5 bp everywhere.

## Run
```
python models/34-crypto-market-making/model.py
```
