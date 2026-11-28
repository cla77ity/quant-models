# 41 · AMT + VWAP with a 4-day value filter: research version

**Markets:** NQ, ES · 1m Dukascopy · 2023–2026

## Idea
O1 rotation from ±1σ → VWAP; O2 pullback to the flipped ±1σ in a trend, target ±2σ; splits by the side of the 4-day value area and by delta.

## Result
O1 −0.11R (2025–26); O2 without the filter −0.10R, with it +0.08 / +0.12R — published as [41-vwap-trend-pullback](../41-vwap-trend-pullback).

## Run
```
python models/41-orochi-vwap-amt/model.py
```
