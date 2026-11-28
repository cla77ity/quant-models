"""
08 · FX trend + carry.   Run from the repository root:  python models/08-fx-trend-carry/model.py

Two classic currency-fund strategies on 9 pairs vs USD + gold, daily data since 2004:
    TREND  — per market, the mean sign of 1, 3 and 12-month returns (−1 … +1)
    CARRY  — long the 3 highest-yielding currencies, short the 3 lowest (earn the rate differential)
Retail conditions: 1–5 bp spread, the broker charges 1% a year to hold any position, portfolio at 10% volatility.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np

from qm import risk  # noqa: E402
from qm.portfolio import backtest, build_data, metrics  # noqa: E402
from qm.universe import FX  # noqa: E402

if __name__ == "__main__":
    D = build_data(FX)
    dates, T = D["dates"], len(D["dates"])
    start = dates[260 + 252]                 # a year of history for the 12-month trend + a year for risk estimation
    print(f"{start} → {dates[-1]} (retail costs, 1%/yr markup)\n")

    S = {
        "Trend": backtest(D, strategy="trend")["ret"],
        "Carry": backtest(D, strategy="carry")["ret"],
        "Trend + carry": backtest(D, strategy="combo")["ret"],
        "Gold: buy and hold": backtest(D, strategy="weights", weights={"XAU": 1.0}, fixed=True)["ret"],
    }
    # EUR/USD buy and hold: exchange rate + EUR−USD rate differential − 1% a year to the broker
    eur = np.zeros(T)
    eur[1:] = D["R"][0, 1:] + D["carry"][0, 1:] - 0.01 / 252
    S["EUR/USD: buy and hold"] = eur

    for name, r in S.items():
        print(f"  {name:<26} {risk.fmt(metrics(D, r, start))}")

    print("\nHalves (before and after 2015), Sharpe:")
    for name in ["Trend", "Carry", "Trend + carry"]:
        a, b = metrics(D, S[name], start, "2015-01-01"), metrics(D, S[name], "2015-01-01")
        print(f"  {name:<16} {a['sharpe']:.2f} → {b['sharpe']:.2f}")

    print("\nCrises (return over the period):")
    crises = [("Lehman, Sep–Dec 2008", "2008-09-01", "2009-01-01"), ("COVID, Feb–Apr 2020", "2020-02-15", "2020-05-01"),
              ("Inflation, 2022", "2022-01-01", "2023-01-01"), ("Yen carry unwind, Jul–Aug 2024", "2024-07-01", "2024-08-31")]
    for nm, a, b in crises:
        idx = [t for t, d in enumerate(dates) if a <= d < b]
        print(f"  {nm:<36} " + "   ".join(f"{k.split(':')[0]} {risk.equity_curve(S[k][idx])[-1] - 1:+.1%}" for k in ["Trend", "Carry", "Gold: buy and hold"]))

    print("\nRobustness of trend + carry (Sharpe):")
    for nm, kw in [("no broker markup", dict(markup=0)), ("2% markup", dict(markup=0.02)), ("costs ×2", dict(cost_mult=2)),
                   ("daily rebalance", dict(rebal=1)), ("monthly rebalance", dict(rebal=21)), ("12-month trend only", dict(horizons=(252,))),
                   ("carry 2 / 2", dict(n_carry=2)), ("15% volatility target", dict(target=0.15))]:
        print(f"  {nm:<26} {metrics(D, backtest(D, strategy='combo', **kw)['ret'], start)['sharpe']:.2f}")
