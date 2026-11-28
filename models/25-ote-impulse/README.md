# 25 · OTE 0.618 impulse + PD-array confluence

**Markets:** NQ, ES · 1m (Dukascopy NAS100 / US500) · 2023–2026 · NY AM 9:30–11:00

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

## Result · 2025–2026
| Costs | Trades | Per week | WR | EV | PF | Sharpe | Max DD |
|---|---|---|---|---|---|---|---|
| before costs | 128 | 1.3 | 38% | +0.47R | — | — | — |
| CME futures (0.4 bp) | 128 | 1.3 | 38% | **+0.42R** | 1.83 | **1.70** | −12.4R |
| CFD (1.0 bp) | 128 | 1.3 | 37% | +0.35R | 1.62 | 1.41 | −14.4R |

| Slice (CME) | Trades | WR | EV | PF |
|---|---|---|---|---|
| NQ | 59 | 34% | +0.35R | 1.63 |
| ES | 69 | 42% | +0.49R | 2.03 |
| ≥ 2 confluences | 23 | 52% | +1.03R | 3.42 |
| control: fixed 2R target, no management | 128 | 45% | +0.29R | 1.49 |
| control: no 4H filter | 262 | 35% | +0.18R | 1.33 |

2023–2024 is weaker: −0.10R per trade (CME); the full 2023–2026 period is +0.14R, Sharpe 0.66, 281 trades.

## Run
```
python models/25-ote-impulse/model.py
```
