"""Standard performance table for intraday models.

Input: DataFrame with one row per trade and columns
    t       entry time, ms UTC
    r       result in R before costs
    risk_bp stop distance as a fraction of price, in basis points (R / price · 1e4)
Costs are a round trip in basis points of notional, converted to R per trade: cost_R = cost_bp / risk_bp.
"""
import numpy as np
import pandas as pd

COSTS = {"CME": 0.4, "CFD": 1.0}      # round trip, bp of notional: CME futures (fees + 1 tick) · index CFD (spread + slippage)


def stats(T, cost_bp, start=None, end=None):
    q = T
    if start is not None:
        q = q[q.t >= pd.Timestamp(start, tz="UTC").value // 10**6]
    if end is not None:
        q = q[q.t < pd.Timestamp(end, tz="UTC").value // 10**6]
    if q.empty:
        return dict(n=0)
    r = (q.r - cost_bp / q.risk_bp).to_numpy()
    day = pd.to_datetime(q.t, unit="ms", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    d = pd.Series(r, index=day.values).groupby(level=0).sum()
    d = d.reindex(pd.bdate_range(d.index.min(), d.index.max()), fill_value=0.0)
    eq = np.cumsum(r)
    weeks = max((q.t.max() - q.t.min()) / 6.048e8, 1)
    win, loss = r[r > 0].sum(), -r[r < 0].sum()
    return dict(n=len(r), per_week=len(r) / weeks, wr=float(np.mean(r > 0)), ev=float(r.mean()),
                pf=float(win / loss) if loss else np.inf,
                sharpe=float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else 0.0,
                t=float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))) if d.std() > 0 else 0.0,
                max_dd=float((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()), total=float(eq[-1]))


def row(T, start="2025-01-01", end=None):
    """One README line: trades/week, WR, EV and Sharpe after CME costs, EV after CFD costs."""
    a, b = stats(T, COSTS["CME"], start, end), stats(T, COSTS["CFD"], start, end)
    return a, b


def daily_stats(ret, dates, start="2025-01-01", end="2100-01-01"):
    """Daily-return strategies: Sharpe, CAGR, max drawdown, monthly win rate and mean monthly return."""
    s = pd.Series(np.asarray(ret, float), index=pd.to_datetime(list(dates)))
    s = s[(s.index >= start) & (s.index < end)]
    eq = (1 + s).cumprod()
    m = (1 + s).groupby(s.index.to_period("M")).prod() - 1
    yrs = len(s) / 252
    return dict(sharpe=float(s.mean() / s.std() * np.sqrt(252)) if s.std() > 0 else 0.0,
                cagr=float(eq.iloc[-1] ** (1 / yrs) - 1), max_dd=float((eq / eq.cummax().clip(lower=1) - 1).min()),
                wr=float((m > 0).mean()), ev=float(m.mean()), months=len(m))


def fmt(s):
    if not s.get("n"):
        return "no trades"
    return (f"n={s['n']:>4}  {s['per_week']:.1f}/wk  WR {s['wr']:.0%}  EV {s['ev']:+.2f}R  PF {s['pf']:.2f}  "
            f"Sharpe {s['sharpe']:.2f}  t {s['t']:+.1f}  maxDD {s['max_dd']:.1f}R")


def report(name, T, periods=(("2025–26", "2025-01-01", None), ("2023–24", "2023-01-01", "2025-01-01"))):
    print(f"\n== {name}")
    for pn, a, b in periods:
        for cn, bp in COSTS.items():
            print(f"  {pn}  {cn} ({bp} bp)  {fmt(stats(T, bp, a, b))}")
