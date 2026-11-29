"""
qm.scalp — 1m scalp trade simulator (models 13–15).

A trade: market entry at the signal minute close, bracket stop and target, time exit.
Rules shared by all scalping models (fixed in advance):
    • US regular session 9:30–16:00 NY only, everything flat by 15:55;
    • minimum hold of 2 minutes: the target is not taken earlier, the stop is always active;
    • stop and target in the same minute = stop (the intrabar order is unknown — assume the worst);
    • one position per instrument, at most 10 trades a day;
    • costs in basis points of price (spread + commission) are converted to R: scalping stops are tight,
      so 1 bp can cost a quarter of R or more — the main enemy of any scalping model.
"""
import numpy as np

from .intraday import Lcg, klines, ny
from .ict import atr14


def load(sym):
    """1m bars of the SYMUSDT perp (QQQ/SPY = NQ/ES proxy) + NY time + 1m ATR14.
    With QM_DATA=cme the proxy is replaced by real CME futures (QQQ → NQ, SPY → ES)."""
    import os
    if os.environ.get("QM_DATA") == "cme":
        from . import cme
        D = cme.load({"QQQ": "NQ", "SPY": "ES"}.get(sym, sym)); D["sym"] = sym; return D
    k = klines(sym, "1m")
    d, m, w = ny(k["t"])
    atr = np.array([np.nan if x is None else x for x in atr14(k["h"], k["l"], k["c"])])
    return dict(sym=sym, t=k["t"], o=k["o"], h=k["h"], l=k["l"], c=k["c"], v=k["v"], date=d, min=m, atr=atr)


def ema(x, n):
    """Exponential moving average: each new value = α·price + (1−α)·previous, α = 2/(n+1)."""
    out, a = np.empty(len(x)), 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def walk(D, i, d, stop, target, max_bars, min_hold=2):
    """Run a trade from the close of minute i. Returns (result in R before costs, exit index)."""
    h, l, c, mins = D["h"], D["l"], D["c"], D["min"]
    entry = c[i]
    R = abs(entry - stop)
    T = (target - entry) * d / R
    for k in range(i + 1, min(len(c), i + 1 + max_bars)):
        if (l[k] <= stop) if d > 0 else (h[k] >= stop):
            return -1.0, k
        if k - i >= min_hold and ((h[k] >= target) if d > 0 else (l[k] <= target)):
            return T, k
        if mins[k] >= 955:                                    # 15:55 NY — flatten
            return (c[k] - entry) * d / R, k
    k = min(len(c) - 1, i + max_bars)
    return (c[k] - entry) * d / R, k


def simulate(D, signals, cost_bp, max_day=10):
    """signals — list of dict(i, dir, stop, target, max_bars) in time order. Applies account rules and costs."""
    trades, busy, per_day = [], -1, {}
    for s in signals:
        i = s["i"]
        if i <= busy or per_day.get(D["date"][i], 0) >= max_day:
            continue
        entry = D["c"][i]
        R = abs(entry - s["stop"])
        if not R > 0:
            continue
        res, k = walk(D, i, s["dir"], s["stop"], s["target"], s["max_bars"])
        trades.append(dict(sym=D["sym"], i=i, t=int(D["t"][i]), dir=s["dir"], R=R, T=(s["target"] - entry) * s["dir"] / R,
                           max_bars=s["max_bars"], gross=res, res=res - cost_bp * 1e-4 * entry / R, cost=cost_bp * 1e-4 * entry / R))
        busy = k
        per_day[D["date"][i]] = per_day.get(D["date"][i], 0) + 1
    return trades


def random_direction(data, trades, runs=200, seed=2024):
    """Same entry time, same stop and target in R, but a coin-flip direction (with the same costs).
    If the model is no better, its DIRECTION signal is worthless."""
    rnd = Lcg(seed)
    out = []
    for _ in range(runs):
        tot = 0.0
        for tq in trades:
            D = data[tq["sym"]]
            d = 1 if rnd() < 0.5 else -1
            entry = D["c"][tq["i"]]
            res, _ = walk(D, tq["i"], d, entry - d * tq["R"], entry + d * tq["T"] * tq["R"], tq["max_bars"])
            tot += res - tq["cost"]
        out.append(tot / len(trades))
    return sorted(out)


def report(name, data, make_signals, variants, costs=(0.0, 0.4, 0.6)):
    """Shared report for scalping models: base version at several cost levels, by instrument, period halves,
    random direction, parameter robustness."""
    from .setups import fmt, stat
    S = lambda lst: stat([x["res"] for x in lst])
    base = {c: sorted([t for D in data.values() for t in simulate(D, make_signals(D), c)], key=lambda x: x["t"]) for c in costs}
    print(f"== {name}")
    for c in costs:
        print(f"  costs {c:.1f} bp{' (no costs)' if c == 0 else ' (CME)' if c == 0.4 else ' (CFD)'}: {fmt(S(base[c]))}")
    tr = base[0.6]
    if tr:
        print(f"  cost of 1 bp in R: median {np.median([x['cost'] / 0.6 for x in tr]):.2f}R per trade")
        for sym in data:
            print(f"    {sym}: {fmt(S([x for x in tr if x['sym'] == sym]))}")
        rnd = random_direction(data, tr)
        a = S(tr)
        if a:
            print(f"  random direction (CFD 0.6 bp): median {rnd[len(rnd) // 2]:+.2f}R, 95% {rnd[int(len(rnd) * 0.95)]:+.2f}R → "
                  f"random is no worse than the model in {sum(x >= a['avgR'] for x in rnd) / len(rnd):.0%}")
    for vname, vmake in variants:
        v = sorted([t for D in data.values() for t in simulate(D, vmake(D), 0.6)], key=lambda x: x["t"])
        print(f"  {vname:<44} {fmt(S(v))}")
    return base
