# 09 · NQ / ES daily trend filter

**Markets:** NQ, ES (continuous futures) · 1D · 2002–2026

## Rules
Long 1x when the close is above the SMA200, otherwise flat; daily rebalance. Benchmarks: buy and hold and a 15% volatility-target variant.
CFD = the same positions + a 2.5% annual holding markup.

## Result · 2025–2026
| Strategy | Sharpe | WR (monthly) | EV (monthly) | Max DD | Futures | CFD |
|---|---|---|---|---|---|---|
| NQ · SMA200 | 0.44 | 57% | +0.63% | −16.4% | +6.3%/yr · Sharpe 0.44 | +4.1%/yr · Sharpe 0.32 |
| NQ · buy and hold | 0.63 | 61% | +1.17% | −22.5% | +12.9%/yr · Sharpe 0.63 | +10.2%/yr · Sharpe 0.52 |
| ES · SMA200 | 0.62 | 57% | +0.60% | −10.9% | +6.9%/yr · Sharpe 0.62 | +4.6%/yr · Sharpe 0.44 |
| ES · buy and hold | 0.72 | 57% | +0.97% | −18.5% | +11.5%/yr · Sharpe 0.72 | +8.8%/yr · Sharpe 0.57 |

SMA200 is a risk filter: over 2002–2026 its Sharpe is close to buy and hold, but the NQ drawdown is −27% instead of −55%.

## Run
```
python models/09-index-cfd-daily/model.py
```
