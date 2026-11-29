# 25 · OTE 0.618 impulse + PD-array confluence

**Markets:** NQ, ES · 1m CME futures (Databento) · 2023–2026 · NY AM 9:30–11:00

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
| CME futures (0.4 bp) | 119 | 1.2 | 32% | **+0.20R** | 1.35 | **0.89** | −13.2R |
| CFD (1.0 bp) | 119 | 1.2 | 31% | +0.13R | 1.21 | 0.58 | −17.3R |

| Slice (CME) | Trades | WR | EV | PF |
|---|---|---|---|---|
| NQ | 50 | 32% | +0.25R | 1.42 |
| ES | 69 | 32% | +0.17R | 1.30 |
| ≥ 2 confluences | 26 | 38% | +0.54R | 1.88 |
| control: fixed 2R target, no management | 119 | 35% | +0.01R | 1.02 |

2023–2024 on CME: −0.06R per trade. On Dukascopy CFD data (proxy used before) 2025–2026 was +0.42R — the edge is about half as large on real futures.
t ≈ 1.2: a candidate edge, not a proven one.

## Run
```
python models/25-ote-impulse/model.py              # CME futures if data-cache/databento exists (QM_DATA=cme)
QM_DATA=duka python models/25-ote-impulse/model.py # free Dukascopy CFD data
```
