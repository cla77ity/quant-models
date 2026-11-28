# 10 · Risk parity + SMA200

**Markets:** 21 markets (7 indices, US Treasuries, gold, silver, oil, 9 currencies) · 1D · 2007–2026

## Rules
Long every non-FX market, weight ∝ 1 / volatility (equal risk contribution); a market below its SMA200 is switched off.
Portfolio volatility target 10% a year, weekly rebalance. CFD = funding rate + broker markup + spread.

## Result · 2025–2026
| Strategy | Sharpe | WR (monthly) | EV (monthly) | Max DD | Futures | CFD |
|---|---|---|---|---|---|---|
| risk parity + SMA200 | 0.61 | 70% | +0.54% | −10.3% | +6.1%/yr · Sharpe 0.61 | +3.5%/yr · Sharpe 0.38 |
| risk parity | 0.72 | 65% | +0.69% | −10.7% | +7.9%/yr · Sharpe 0.72 | +5.0%/yr · Sharpe 0.48 |
| 60/40 (US500 + US 10Y) | 0.51 | 65% | +0.44% | −11.1% | +5.0%/yr · Sharpe 0.51 | +2.4%/yr · Sharpe 0.28 |
| US500, buy and hold | 0.55 | 48% | +0.75% | −19.2% | +8.4%/yr · Sharpe 0.55 | +5.7%/yr · Sharpe 0.40 |

Over 2007–2026 the SMA200 filter does the main job: drawdown −23% vs −35% for plain risk parity and −59% for US500.

## Run
```
python models/10-cfd-risk-parity/model.py
```
