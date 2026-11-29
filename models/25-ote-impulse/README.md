# 25 · OTE 0.618 impulse + PD-array confluence

**Markets:** NQ, ES · 1m CME futures (Databento) · 2017–2026 · NY AM 9:30–11:00

## Rules (long; short mirrored)
| | |
|---|---|
| Impulse | low O → high X on 5m bars within the last 4 hours, X − O ≥ 2·ATR(5m); pullback started, 0.618 not yet touched |
| Entry | limit at 0.618 = X − 0.618·(X − O) |
| Confluence | CE of an untouched FVG / OB / RB on 5m, 15m, 1H or 4H within 0.15·ATR(5m) of the level, ≥ 1 |
| Filter | 4H structural uptrend (close above the last fractal swing high) |
| Stop | 0.79 − 0.1·ATR(5m) |
| Exit | break-even at +1.5R → trail max − 2·ATR(5m) → target 4R; flat at 15:55 |

Fills on 1m: stop and target in the same minute = stop; trade management applies from the next minute.

## Result · 2025–2026 · CME futures
| Costs | Trades | Per week | WR | EV | PF | Sharpe | Max DD |
|---|---|---|---|---|---|---|---|
| before costs | 119 | 1.2 | 32% | +0.25R | — | — | — |
| CME futures (0.4 bp) | 119 | 1.2 | 32% | **+0.21R** | 1.36 | **0.90** | −13.1R |
| CFD (1.0 bp) | 119 | 1.2 | 31% | +0.14R | 1.22 | 0.60 | −17.1R |

| Slice (CME) | Trades | WR | EV | PF |
|---|---|---|---|---|
| NQ | 50 | 32% | +0.25R | 1.42 |
| ES | 69 | 32% | +0.18R | 1.31 |
| ≥ 2 confluences | 27 | 37% | +0.52R | 1.88 |
| control: fixed 2R target, no management | 119 | 35% | +0.01R | 1.02 |

Earlier years on CME do not hold up: 2017–2024 0.00R per trade (621 trades), 2017–2026 +0.03R (740 trades, t 0.5).
By year: 2017 −0.17R, 2018 +0.21R, 2019 −0.15R, 2020 +0.10R, 2021 +0.19R, 2022 −0.10R, 2023 −0.07R, 2024 −0.05R, 2025 +0.32R, 2026 +0.06R.
ES alone 2017–2026: +0.10R (381 trades, t 1.2); NQ alone −0.05R. On Dukascopy CFD data 2025–2026 was +0.42R.
The 2025–2026 result rests mostly on 2025; treat the model as a candidate, not a proven edge.

## Run
```
python models/25-ote-impulse/model.py              # CME futures if data-cache/databento exists (QM_DATA=cme)
QM_DATA=duka python models/25-ote-impulse/model.py # free Dukascopy CFD data
```
