# 44 · VWAP + volume profile with the VWAP state switch — failed

**Markets:** NQ, ES · 1m CME futures (Databento), signals on 2m bars · 2017–2026 · entries 10:30–15:30 NY

> Rules from a public scalping video that combines session VWAP and the prior-session volume profile:
> a flat VWAP means rotation (fade the edges), a sloped VWAP means imbalance (buy pullbacks), and the best edge is where both tools agree.

## Rules (long; short mirrored)
| | |
|---|---|
| VWAP | session anchor 9:30 NY, HLC3, σ bands 1 / 1.5 / 2; trusted after the first hour |
| Profile | yesterday's regular session, value area 68%, POC |
| State | slope = 30-minute VWAP change / σ: flat if \|slope\| < 0.3, sloped otherwise |
| E1 confluence fade | flat VWAP; VAL within 0.25σ of VWAP −1σ; a 2m bar pierces the zone and closes back above → TP1 VWAP (50%, break-even), TP2 +1σ |
| E2 confluence breakout | two 2m closes below the confluence zone, retest of the VAL from below within 30 min → short, 2R |
| E3 flat extreme fade | flat VWAP; pierce of −1.5σ and a close back above → TP1 VWAP, TP2 +1σ |
| E4 sloped pullback | slope ≥ 0.3, dip to +1σ with a close above → hold until the VWAP flattens (slope < 0.15) |
| E5 failed auction | flat VWAP; one 2m close below the VAL, the next back inside → TP1 POC, TP2 VAH |
| E6 re-acceptance | ≥ 30 min below the VAL, two closes inside, VWAP sloped up → TP1 POC, TP2 VAH |
| Stop | beyond the signal bar (E5/E6: last 6 minutes) − 0.1·ATR(1m), at least 0.02% of price |

Fills on 1m after the entry; stop and target in the same minute = stop. Order-flow confirmation from the video is not coded.

## Result · 2025–2026 · CME futures
| Setup | Trades | Per week | WR | EV before costs | After costs: CME | After costs: CFD | 2017–2026 CME |
|---|---|---|---|---|---|---|---|
| E1 confluence fade | 189 | 2.0 | 40% | +0.04R | **−0.05R** | −0.17R | −0.18R (887) |
| E2 confluence breakout | 215 | 2.3 | 35% | +0.05R | **−0.05R** | −0.20R | −0.07R (1286) |
| E3 ±1.5σ fade | 4941 | 50.0 | 22% | −0.04R | **−0.13R** | −0.26R | −0.16R (26 096) |
| E4 sloped pullback | 693 | 7.0 | 20% | +0.07R | **−0.02R** | −0.16R | −0.05R (3422) |
| E5 failed auction | 361 | 3.7 | 33% | −0.07R | **−0.13R** | −0.23R | −0.05R (2268) |
| E6 re-acceptance | 19 | 0.2 | 74% | +0.30R | **+0.28R** | +0.25R | −0.04R (151) |

The VWAP state filter does not help: E1/E3/E5 on a sloped VWAP give −0.32R / −0.14R / +0.16R.
E6 is positive in 2025–26 on 19 trades only; over 2017–2024 it is −0.09R (132 trades).
Median stops are 5–7 bp (NQ ≈ 13–18 points), so CME costs take 0.06–0.08R per trade and CFD costs 0.15–0.2R.

## Run
```
python models/44-vwap-vp-state/model.py
```
