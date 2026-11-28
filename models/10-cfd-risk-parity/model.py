"""
10 · Portfolio strategies on a plain CFD account (21 markets).   Run:  python models/10-cfd-risk-parity/model.py

Markets: 7 indices, US Treasuries, gold, silver, oil (CFDs via total-return ETFs) + 9 currencies.
Strategies (10% annual risk, weekly rebalance):
    Risk parity         — long every non-FX market, weight ∝ 1 / volatility (equal risk contribution)
    Risk parity + SMA200 — the same, but a market below its 200-day average is switched off
    Trend long/short    — the CTA recipe across all 21 markets
    Risk parity + trend — 50/50
Benchmarks: US500 buy and hold and 60/40 (equities / bonds).
"""
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm import risk  # noqa: E402
from qm.portfolio import backtest, build_data, first_trading_day, mask, metrics  # noqa: E402
from qm.universe import FUNDS, FX  # noqa: E402

FX_CFD = [replace(a, markup=0.01) for a in FX if a.key != "XAU"]   # gold is already in FUNDS (via GLD)
ALL = FUNDS + FX_CFD

if __name__ == "__main__":
    D = build_data(ALL, "2004-01-01")
    start, split = first_trading_day(D), "2016-01-01"
    no_bonds = mask(D, [a.key for a in ALL if a.key not in ("UST10", "UST30")])
    print(f"{start} → {D['dates'][-1]}: CFD (rate + markup + spread)\n")

    S = [("Risk parity", D, dict(strategy="rp")), ("Risk parity + SMA200", D, dict(strategy="rpsma")),
         ("Trend long/short, 21 markets", D, dict(strategy="trend")), ("Risk parity + trend 50/50", D, dict(strategy="rptrend")),
         ("US500: buy and hold", D, dict(strategy="weights", weights={"US500": 1.0}, fixed=True)),
         ("60/40: US500 + US 10Y", D, dict(strategy="weights", weights={"US500": 0.6, "UST10": 0.4}, fixed=True))]
    rets = {}
    for name, data, kw in S:
        r = backtest(data, **kw)["ret"]
        rets[name] = r
        a, b = metrics(D, r, start, split), metrics(D, r, split)
        print(f"  {name:<28} {risk.fmt(metrics(D, r, start))}  before/after 2016: {a['sharpe']:.2f}/{b['sharpe']:.2f}")

    print("\nRobustness (Sharpe):")
    for nm, st in [("Risk parity", "rp"), ("Risk parity + SMA200", "rpsma"), ("Risk parity + trend", "rptrend")]:
        cells = [("no bonds", backtest(no_bonds, strategy=st)), ("no markup", backtest(D, strategy=st, markup=0)),
                 ("markup ×2", backtest(D, strategy=st, markup_mult=2)), ("monthly rebalance", backtest(D, strategy=st, rebal=21))]
        print(f"  {nm:<22} " + "   ".join(f"{c}: {metrics(D, bt['ret'], start)['sharpe']:.2f}" for c, bt in cells))
