"""
09 · NQ and ES as daily positions on a CFD account.   Run:  python models/09-index-cfd-daily/model.py

Prices — continuous NQ=F / ES=F futures since 2000. CFD = futures − a 2.5% annual broker holding markup.
Compares buy and hold, trend filters (SMA200 / SMA50), volatility sizing and long/short trend.
In brackets — the same strategies on real CME futures (no markup): shows how much the CFD costs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm import risk  # noqa: E402
from qm.portfolio import backtest, build_data, mask, metrics  # noqa: E402
from qm.universe import FX, INDEX  # noqa: E402

STRATS = [
    ("Buy and hold (1x)", dict(strategy="long", fixed=True)),
    ("SMA200 (1x)", dict(strategy="sma", sma_n=200, fixed=True)),
    ("SMA50 (1x)", dict(strategy="sma", sma_n=50, fixed=True)),
    ("Long, 15% volatility target", dict(strategy="long", target=0.15)),
    ("SMA200 + 15% target", dict(strategy="sma", sma_n=200, target=0.15)),
    ("Trend long/short (15%)", dict(strategy="trend", target=0.15)),
    ("Trend long only (15%)", dict(strategy="trendLO", target=0.15)),
]

if __name__ == "__main__":
    D = build_data(INDEX, "2000-01-01")
    start = D["dates"][260 + 252]
    print(f"NQ/ES: trading from {start} to {D['dates'][-1]}")
    for key in ["NQ", "ES"]:
        print(f"\n== {key}: CFD with a 2.5% markup  (in brackets — CME futures)")
        for name, kw in STRATS:
            cfd = metrics(D, backtest(D, only=key, rebal=1, **kw)["ret"], start)
            fut = metrics(D, backtest(D, only=key, rebal=1, markup=0, **kw)["ret"], start)
            print(f"  {name:<32} {cfd['cagr']:+.1%} ({fut['cagr']:+.1%})  Sharpe {cfd['sharpe']:.2f} ({fut['sharpe']:.2f})  max DD {cfd['max_dd']:.0%}")

    print("\n== Trend portfolio at 10% volatility: do indices help an FX trend?")
    DM = build_data(FX + INDEX)
    s = DM["dates"][260 + 252]
    for name, keys in [("FX + gold", [a.key for a in FX]), ("FX + gold + NQ + ES", [a.key for a in FX + INDEX]), ("NQ + ES + gold only", ["NQ", "ES", "XAU"])]:
        m = metrics(DM, backtest(mask(DM, keys), strategy="trend")["ret"], s)
        print(f"  {name:<28} {risk.fmt(m)}")
