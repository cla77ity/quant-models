"""
Model E — risk parity + SMA200 across indices and metals.

Run from the repository root:   python models/11-model-e/model_e.py

What the script does:
    1. Builds data for 9 markets (total-return ETFs as a CFD approximation).
    2. Runs the model at three broker fee levels: 0 (futures), 2.5% a year (typical CFD markup), measured swaps of a retail CFD broker.
    3. Prints risk metrics for development (2007–2016), validation (2017–2026) and the full period + tail risk and Monte Carlo.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # so that the qm package in the repository root is found
import numpy as np

from qm import risk  # noqa: E402  (importing qm switches output to UTF-8)
from qm.portfolio import Asset, build_data, backtest, metrics, first_trading_day, mask

# --- markets: total-return ETFs instead of CFDs (cost — spread in bp)
def F(key, sym, cost, cls):
    return Asset(key=key, sym=sym, cost=cost, fund=True, markup=0.025, rp=True, cls=cls, max_move=0.3)

ASSETS = [F("US500", "SPY", 1, "eq"), F("US100", "QQQ", 1, "eq"), F("US30", "DIA", 1.5, "eq"), F("US2000", "IWM", 1.5, "eq"),
          F("GER40", "EWG", 1.5, "eq"), F("JP225", "EWJ", 1.5, "eq"), F("UK100", "EWU", 1.5, "eq"),
          F("XAU", "GLD", 3, "metal"), F("XAG", "SLV", 5, "metal")]

# --- measured long swaps of a retail CFD broker (11.2026): annual swap minus the central-bank rate = markup
RETAIL_SWAP_MARKUP = {"US500": 0.048, "US100": 0.042, "US30": 0.032, "US2000": 0.079, "GER40": 0.025, "JP225": 0.021,
                 "UK100": 0.044, "XAU": 0.069, "XAG": 0.082}

# --- model E rules: equities and metals get equal risk (7 indices share the equity budget, 2 metals the metals budget)
counts = {"eq": 7, "metal": 2}
WTS = {a.key: 1 / counts[a.cls] for a in ASSETS}
RULES = dict(strategy="rpsma", wts=WTS, rebal=1, cov_len=60, band=0.25)


def run(D, label, **cost):
    bt = backtest(D, **RULES, **cost)
    start = first_trading_day(D)
    dev, test, full = metrics(D, bt["ret"], start, "2017-01-01"), metrics(D, bt["ret"], "2017-01-01"), metrics(D, bt["ret"], start)
    print(f"  {label:<34} development {dev['sharpe']:.2f} | validation {test['sharpe']:.2f} | full period: {risk.fmt(full)}")
    return bt, start


if __name__ == "__main__":
    print("Loading data (cache data-cache/) ...")
    D = build_data(ASSETS, "2004-01-01")
    print(f"Data {D['dates'][0]} → {D['dates'][-1]}, all markets trade from {first_trading_day(D)}\n")

    print("Model E Sharpe and risk:")
    run(D, "no markup (futures / ETF)", markup=0)
    run(D, "CFD, 2.5% annual markup")
    import copy
    D_swap = {**D, "assets": [copy.replace(a, markup=RETAIL_SWAP_MARKUP[a.key]) for a in ASSETS]}
    bt, start = run(D_swap, "CFD, measured broker swaps")

    # tail risk and Monte Carlo for the measured-swap variant
    idx = [t for t, d in enumerate(D["dates"]) if d >= start]
    r = bt["ret"][idx]
    dds = risk.bootstrap_drawdowns(r, runs=1000)
    print(f"\nMeasured swaps, tails: worst day {r.min():.2%}, VaR99 {risk.var_historical(r):.2%} "
          f"(Gaussian {risk.var_parametric(r):.2%}), CVaR99 {risk.cvar_historical(r):.2%}")
    print(f"Monte Carlo (1000 block permutations of 20 days): drawdown median {np.median(dds):.1%}, worst 5% {np.quantile(dds, 0.05):.1%}")
    last_date, w = bt["w_hist"][-1]
    print(f"\nModel weights on {last_date}: " + "  ".join(f"{a.key} {x:.3f}" for a, x in zip(ASSETS, w)))
