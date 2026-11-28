# 01 · Macro regime filter

**Markets:** Nasdaq-100, S&P 500 · 1D · 2008–2026

## Rules
10 macro factors, each used only after its publication lag: Fed net liquidity, 10Y yield, dollar, VIX, 2Y vs the Fed funds rate, real yield,
inflation trend, credit spread, VIX term structure, NFCI. Each scores −1 / 0 / +1; the score is the sum.
Position: long when price is above its SMA50 **and** the score is ≥ 0, otherwise flat. Rules set on 2008–2016.

## Result · 2025–2026 (Nasdaq-100)
| Strategy | Sharpe | WR (monthly) | EV (monthly) | Max DD | Futures | CFD (2.5%/yr) |
|---|---|---|---|---|---|---|
| trend + macro filter | 0.11 | 35% | +0.13% | −21.1% | +0.6%/yr · Sharpe 0.11 | −0.7%/yr · Sharpe 0.00 |
| trend (price > SMA50) | 0.80 | 35% | +0.93% | −14.0% | +10.6%/yr · Sharpe 0.80 | +8.8%/yr · Sharpe 0.68 |
| buy and hold | 0.65 | 57% | +1.21% | −22.9% | +13.5%/yr · Sharpe 0.65 | +10.7%/yr · Sharpe 0.55 |

2025–2026 is the filter's weakest stretch; 2017–2026: trend + macro Sharpe 0.99 vs 0.85 for buy and hold, drawdown −21.1% vs −35.6%.

## Run
```
python models/01-macro-regime/model.py
```
