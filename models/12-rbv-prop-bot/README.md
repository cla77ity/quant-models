# 12 · RBV with evaluation-account risk rules — failed

**Markets:** NAS100, US500 (CFD) · 5m · 2026

> The RBV model (folder 04) with evaluation-account risk rules: static 4% drawdown, trading stops at a 1% daily loss or 1% daily gain,
> ≤ 10 trades a day. On the original sample +0.22R at CFD spreads (t 1.2), but model 04 itself is negative on 2023–2026 (−0.16R).

## Result
| Condition | Result |
|---|---|
| RBV without volume filters, 0.6 bp costs | +0.22R per trade, 180 trades, t 1.2 |
| break-even cost | ~1.2 bp |
| zero-edge strategy (mean subtracted) | reaches +4% before −4% in 35–50% of starts |

Passing an evaluation proves nothing: a zero-expectancy strategy passes it in almost half of the attempts.

## Run
```
python models/12-rbv-prop-bot/prop_sim.py
```
