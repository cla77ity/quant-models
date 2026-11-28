# 38 · Liquidity bias study — failed

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
Which liquidity (PDH/PDL, Asia, London) is swept by 9:29 NY and which nearest pool is taken first.

## Result
The nearest pool is taken first 70% (NQ) / 65% (ES) of the time — exactly the random-walk expectation (69%); with model 25 no variant beats the 4H filter.

## Run
```
python models/38-liquidity-bias/model.py
```
