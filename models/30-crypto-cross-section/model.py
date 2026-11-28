"""
30 · Crypto cross-section: momentum and funding carry across all Binance USDT perps (since 2021, including delisted coins).
Run:  python models/30-crypto-cross-section/model.py

Idea — instead of guessing BTC's direction, rank coins against each other and hold a portfolio:
    • MOM  — momentum: 28-day return. Long the 5 strongest, short the 5 weakest, 10% of capital per coin.
    • MOM-L — long the 5 strongest only (20% each); benchmarks — BTC and an equal-weight universe.
    • CARRY — 7-day funding. Short the 5 coins with the highest funding (longs pay them), long the 5 with the lowest.
Universe on each date: coins with ≥ 60 days of history, top 30 by 30-day turnover. Weekly rebalance
(Monday 00:00 UTC) on data up to Sunday's close. Perp returns include funding (longs pay,
shorts receive). Costs: turnover × 10 bp (taker + slippage), checked at 20 bp.
Parameters (28 days, 5 coins, 7 days) fixed in advance, not tuned. Periods: 2021–2023 and 2024–2026.
For robustness — the same selection with 7 and 56-day windows (not for selection, only to see whether 28 is luck).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_universe as bu  # noqa: E402

TOP, N, MIN_HIST = 30, 5, 60
COST = 10.0
SPLIT = pd.Timestamp("2024-01-01")


def panel():
    d = bu.daily()
    d["day"] = pd.to_datetime(d.t, unit="ms").dt.normalize()
    C = d.pivot_table(index="day", columns="sym", values="c")
    QV = d.pivot_table(index="day", columns="sym", values="qv")
    f = bu.funding()
    f["day"] = pd.to_datetime(f.t, unit="ms").dt.normalize()
    FD = f.groupby(["day", "sym"]).rate.sum().unstack().reindex(C.index).fillna(0.0)
    FD = FD.reindex(columns=C.columns, fill_value=0.0)
    return C, QV, FD


def backtest(C, QV, FD, kind, look=28, cost=COST):
    R = C.pct_change(fill_method=None)            # NaN if the coin does not exist yet / any more
    days = C.index
    mondays = [i for i, d in enumerate(days) if d.dayofweek == 0 and i > MIN_HIST + look]
    w = pd.Series(dtype=float)
    out = []
    hist = C.notna().rolling(MIN_HIST).sum()
    adv = QV.rolling(30, min_periods=20).mean()
    for k, i in enumerate(mondays):
        j = i - 1                                  # data up to Sunday's close
        ok = (hist.iloc[j] >= MIN_HIST) & C.iloc[j].notna()
        uni = adv.iloc[j][ok].nlargest(TOP).index
        if len(uni) < 2 * N:
            continue
        if kind in ("MOM", "MOM-L"):
            sig = (C.iloc[j][uni] / C.iloc[j - look][uni] - 1).dropna()
        else:
            sig = -FD.iloc[j - look + 1:j + 1][uni].sum()          # low funding = high signal (long)
        sig = sig.dropna().sort_values()
        new = pd.Series(0.0, index=C.columns)
        if kind == "MOM-L":
            new[sig.index[-N:]] = 1.0 / N
        elif kind == "EW":
            new[uni] = 1.0 / len(uni)
        else:
            new[sig.index[-N:]] = 0.5 / N
            new[sig.index[:N]] = -0.5 / N
        turn = (new - w.reindex(new.index, fill_value=0.0)).abs().sum()
        end = mondays[k + 1] if k + 1 < len(mondays) else len(days)
        cur = new.copy()
        for t in range(i, end):
            r = R.iloc[t].reindex(cur.index)
            fd = FD.iloc[t].reindex(cur.index).fillna(0.0)
            live = cur[cur != 0]
            rr = r[live.index].fillna(0.0)            # delisted coin — 0 from then on (position closed at the last price)
            pnl = (live * rr).sum() - (live * fd[live.index]).sum()
            if t == i:
                pnl -= turn * cost * 1e-4
            out.append((days[t], pnl))
            gone = live.index[r[live.index].isna() & C.iloc[t][live.index].isna()]
            cur[gone] = 0.0
            cur[live.index] = cur[live.index] * (1 + rr)            # weights drift with price until the rebalance
        w = cur
    return pd.Series(dict(out)).sort_index()


def summ(r):
    if len(r) < 30:
        return "—"
    ann = r.mean() * 365
    vol = r.std() * np.sqrt(365)
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    return f"year {ann:+6.1%}  vol {vol:5.1%}  Sharpe {ann / vol if vol else 0:+.2f}  max DD {dd:6.1%}"


if __name__ == "__main__":
    C, QV, FD = panel()
    print(f"coins in the data: {C.shape[1]}, days: {C.shape[0]} ({C.index[0].date()} — {C.index[-1].date()})")
    btc = C["BTC"].pct_change().dropna()
    runs = {"MOM 28d long-short": ("MOM", 28), "MOM-L 28d long only": ("MOM-L", 28), "CARRY funding 7d": ("CARRY", 7),
            "EW whole universe (benchmark)": ("EW", 28)}
    res = {}
    for name, (k, lk) in runs.items():
        res[name] = backtest(C, QV, FD, k, lk)
    res["BTC buy and hold"] = btc.reindex(res["MOM 28d long-short"].index).fillna(0.0)
    print("\n== Summary, 10 bp costs on turnover, funding included")
    for name, r in res.items():
        print(f"  {name:<30} 2021–23: {summ(r[r.index < SPLIT])}")
        print(f"  {'':<30} 2024–26: {summ(r[r.index >= SPLIT])}")
        by = " ".join(f"{y}:{(1 + g).prod() - 1:+.0%}" for y, g in r.groupby(r.index.year))
        print(f"  {'':<30} by year: {by}")
    print("\n== Robustness: other windows (not for selection)")
    for k, lk in (("MOM", 7), ("MOM", 56), ("CARRY", 3), ("CARRY", 14)):
        r = backtest(C, QV, FD, k, lk)
        print(f"  {k} {lk}d   2021–23: {summ(r[r.index < SPLIT])}  |  2024–26: {summ(r[r.index >= SPLIT])}")
    print("\n== Costs 20 bp")
    for name, (k, lk) in list(runs.items())[:3]:
        r = backtest(C, QV, FD, k, lk, cost=20.0)
        print(f"  {name:<30} 2021–23: {summ(r[r.index < SPLIT])}  |  2024–26: {summ(r[r.index >= SPLIT])}")
    corr = pd.DataFrame({k: v for k, v in res.items()}).corr().round(2)
    print("\n== Correlation of daily returns\n" + corr.to_string())
