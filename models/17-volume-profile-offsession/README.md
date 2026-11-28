# 17 · Volume profile outside session opens — failed

**Markets:** QQQ/SPY perps · 1m · 2026

## Idea
24-hour CME day, prior 24-hour profile, no entries in the first hour of the Tokyo / London / New York opens.

## Result
A −0.13R, B −0.13R, C +0.01R at 0.6 bp; blocking the opens made A/B worse than the control (+0.03 / −0.06R).

## Run
```
python models/17-volume-profile-offsession/model.py
```
