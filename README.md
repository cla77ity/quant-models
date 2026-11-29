# Quant models

Backtests of intraday and portfolio models on index futures and CFDs. One folder per model: rules, code, results.
Rules are fixed before a run; every figure is after costs and on the same data.

## Intraday · 2025–2026 · real CME futures
| # | Model | Market | Trades | Per week | WR | PF | Sharpe | EV before costs | After costs: CME | After costs: CFD |
|---|---|---|---|---|---|---|---|---|---|---|
| 25 | [OTE 0.618 impulse + PD-array confluence](models/25-ote-impulse) | NQ, ES · 1m | 119 | 1.2 | 32% | 1.36 | 0.90 | +0.25R | **+0.21R** | +0.14R |

WR, PF and Sharpe are after CME costs. EV is the mean trade result in R (1R = the trade's risk).
Sharpe is computed on daily P&L in R, annualised. Model 25 over 2017–2026 on CME: +0.03R per trade (740 trades); the 2025–26 result rests mostly on 2025.
Models 39 and 41 were profitable on Dukascopy CFD data but not on real CME futures (0.00R / +0.01R) and are now marked failed.

## Daily portfolios · 2025–2026
| # | Model | Market | Sharpe | WR (monthly) | EV (monthly) | Max DD | After costs: futures | After costs: CFD |
|---|---|---|---|---|---|---|---|---|
| 01 | [Macro regime filter](models/01-macro-regime) | Nasdaq-100 · 1D | 0.11 | 35% | +0.13% | −21.1% | +0.6%/yr · Sharpe 0.11 | −0.7%/yr · Sharpe 0.00 |
| 09 | [NQ SMA200 trend filter](models/09-index-cfd-daily) | NQ · 1D | 0.44 | 57% | +0.63% | −16.4% | +6.3%/yr · Sharpe 0.44 | +4.1%/yr · Sharpe 0.32 |
| 10 | [Risk parity + SMA200](models/10-cfd-risk-parity) | 21 markets · 1D | 0.61 | 70% | +0.54% | −10.3% | +6.1%/yr · Sharpe 0.61 | +3.5%/yr · Sharpe 0.38 |
| 11 | [Model E: risk parity + SMA200](models/11-model-e) | 7 indices + metals · 1D | 1.18 | 70% | +1.18% | −13.9% | +14.5%/yr · Sharpe 1.18 | +12.4%/yr · Sharpe 1.03 |

WR and EV are monthly (share of positive months, mean month). Model 01 over 2023–2026: Sharpe 0.97.

Every researched model is in [`models/`](models), including the ones without an edge; those are marked **failed** in their README title.

## Methodology
- **Data.** NQ / ES 1m — real CME Globex futures from Databento (volume-rolled front month, ratio back-adjusted at rolls, real exchange volume; 2017–2026); the CME trade tape with the aggressor side for NQ, 2026, 9:30–11:00 NY (real delta and footprint); Dukascopy NAS100 / US500 CFD 1m as a free fallback (1m return correlation with CME 0.94 NQ / 0.97 ES, but synthetic volume). Daily — Yahoo (futures, total-return ETFs); macro — FRED with publication lags; Nasdaq-100 index options (NDX, NDXP) open interest from Databento OPRA for gamma exposure; crypto — Binance data archive.
- **Round-trip costs.** CME futures — 0.4 bp of notional (fees + 1 tick); index CFD — 1.0 bp (spread + slippage). Portfolios: CFD = positions + an annual holding fee (2.5% or measured swaps).
- **Execution.** Entry at a bar close or by limit; stop and target in the same bar = stop; no lookahead.
- **Selection.** The tables above list only models with positive expectancy after CME costs. Both tables are rebuilt with one command.

## Layout
```
qm/          shared code: data, risk, portfolio, universe (daily data and portfolios) · cme (Databento CME futures, tape, footprint), duka, intraday, ict, ote ·
             ndx_options (NDX gamma exposure) ·
             binance_data, binance_universe (crypto) · setups, scalp (ICT and scalping engines) · stats (trade metrics)
models/NN-*/ one model: README.md (rules and result) and model.py
summary.py   both tables above: python summary.py [--from 2025-01-01]
data-cache/  data cache, created on the first run (not in git)
```

## Run
Python 3.10+, `pip install numpy pandas` (plus `databento scipy` for the CME and options data).
```
python summary.py
python models/25-ote-impulse/model.py
```
Intraday models use CME data when `data-cache/databento` exists (paid Databento data, `qm/cme.download()` with `DATABENTO_API_KEY`), otherwise free Dukascopy 1m bars (`QM_DATA=duka`, first download ~15 minutes per instrument). FRED series (model 01) need Node.js or curl.

_Research, not investment advice._
