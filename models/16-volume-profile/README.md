# 16 · Volume profile: prior-day POC / VAH / VAL — failed

**Markets:** QQQ/SPY perps (NQ/ES proxy) · 1m · 2026

## Idea
Prior-day profile; setups: A — the 80% rule, B — fade from the VA edge to the POC, C — breakout with acceptance.

## Result
A −0.11R (42 trades); B +0.11R (t 0.6), but −0.12 / −0.22R with a 60% / 80% VA; C 0.00R at 0.6 bp.

## Run
```
python models/16-volume-profile/model.py
```
