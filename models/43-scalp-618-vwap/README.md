# 43 · Scalp: 0.618 pullback + session VWAP — failed

**Markets:** NQ, ES · 1m CME futures (Databento) · 2023–2026 · touches 9:32–10:59 NY

> The scalp setup from the manual-trading journal, coded as fixed rules. Negative on real CME futures in both periods.

## Rules (long; short mirrored)
| | |
|---|---|
| Units | sizes in NQ points at NQ = 25 000, converted to bp of price (1 pt = 0.4 bp); ES uses the same bp × 0.62 (median 1m range of ES vs NQ, 2023–24) |
| VWAP | session VWAP from 9:30 NY on the typical price, ±1σ (volume-weighted); at the touch minute only closed minutes are used |
| Impulse | H = highest high of the last 30 closed minutes, L = lowest low of the 30 minutes before H, H − L ≥ 25 pt (10 bp) |
| Touch | first minute after H with low ≤ F = H − 0.618·(H − L) |
| Confluence | F within 2.5 pt (1 bp) of VWAP, +1σ or −1σ |
| Trend | previous close above VWAP, VWAP rising over 5 minutes, 4H structure trend up (closed 4H bars) |
| Entry | market at the close of the next minute if it closes back above F; one attempt per wave |
| Stop | touch extreme − 2 ticks; widened to 5 pt if closer, trade skipped if wider than 15 pt |
| Target | nearest of VWAP / wave high above the entry, clipped to 1.5R…2R; time exit after 15 minutes |
| Limits | one open trade per instrument, at most 6 trades a day, stop for the day after −3R; stop and target in the same minute = stop |

Controls: random direction on the same entries, no VWAP confluence (plain 0.618), no trend filters, without the top 5 trades,
per instrument and year, +1 and +2 ticks of slippage, look-ahead check (signals re-derived on data cut at the entry minute).

## Result · 2025–2026 · CME futures
| Costs | Trades | Per week | WR | EV | PF | Sharpe | Max DD |
|---|---|---|---|---|---|---|---|
| before costs | 22 | 0.3 | 27% | −0.30R | 0.59 | −0.95 | −9.0R |
| CME futures (0.4 bp) | 22 | 0.3 | 27% | **−0.41R** | 0.49 | −1.30 | −10.6R |
| CFD (1.0 bp) | 22 | 0.3 | 27% | −0.58R | 0.37 | −1.76 | −13.0R |

2023–2024: −0.54R on CME (32 trades). Median stop 3.7 bp (NQ 12.9 pt), so 1 bp of costs = 0.27R; 73% of trades exit at the stop.
The footprint confirmation used in manual trading is not part of these rules.

## Run
```
python models/43-scalp-618-vwap/model.py
```
