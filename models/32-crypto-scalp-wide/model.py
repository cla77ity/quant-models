"""
32 · Crypto scalps where fees are small relative to the move: BTC and ETH (Binance USDⓈ-M), 1m bars 2023–2026.
Run:  python models/32-crypto-scalp-wide/model.py

Why earlier scalps died: the BTC spread is ~0.1 bp, but fees are 1.8 bp (maker) / 4.5 bp (taker) per side.
With a 5–10 bp stop a round trip of fees costs 0.5–1R. Here — ideas with a 30–100 bp stop or expected move, where fees
cost 0.05–0.15R. Rules fixed in advance, one variant per idea.

A · US OPENING RANGE BREAKOUT (ORB). Range 9:30–9:45 New York (15:30–15:45 CET). The first break of the range high or
    low between 9:45 and 11:00 → stop-order entry at the level (on a gap — at the minute's open), stop — the other
    side of the range, target 2R, exit at 12:00 NY. Skip if the range is < 15 bp (fees would eat it) or > 150 bp.
    Costs: taker entry 4.5 + 1 bp slippage; exit: target maker 1.8, stop and time taker 4.5 + 1.
B · FUNDING BEFORE SETTLEMENT. Settlement at 00/08/16 UTC. If the settlement rate is ≥ 0.03% (three times the base) — short 60 min
    before settlement, exit at settlement (longs close to avoid paying); rate ≤ −0.01% — long.
    The rate is taken at settlement: the exchange shows the forecast in real time and it barely changes in the last hour.
    Costs 9 bp round trip (taker both ways) and 4 bp (maker both ways).
C · US SESSION-END MOMENTUM. Sign of the 9:30–15:30 NY return → position in the same direction for 15:30–16:00 NY
    (like the "last half hour" effect in equities and in BTC studies). Costs 9 / 4 bp.
Periods: 2023–2024 and 2025–2026.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_data as bn  # noqa: E402
from qm import binance_universe as bu  # noqa: E402

SYMS = ("BTC", "ETH")
SPLIT = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6


def load():
    return {s: bn.as_D(s, np.load(ROOT / f"data-cache/BN_{s}_1m.npz")["a"]) for s in SYMS}


def summary(df, col, risk=None):
    """Mean result, t by day, Sharpe of daily P&L (annualised over 365 days — crypto trades every day)."""
    if len(df) < 30:
        return f"n={len(df):>4}  —"
    g = df.groupby("day")[col].sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))
    days = pd.date_range(pd.to_datetime(df.t.min(), unit="ms").normalize(), pd.to_datetime(df.t.max(), unit="ms").normalize(), freq="D")
    gd = g.copy(); gd.index = pd.to_datetime(gd.index * 86_400_000, unit="ms")
    d = gd.reindex(days, fill_value=0.0)
    sh = d.mean() / d.std() * np.sqrt(365) if d.std() > 0 else 0
    unit = "R" if risk else " bp"
    return f"n={len(df):>4}  {df[col].mean():+7.2f}{unit} (t {t:+.1f})  win {np.mean(df[col] > 0):.0%}  Sharpe {sh:+.2f}"


# ------------------------------------------------------------ A · US opening ORB
def orb(D, sym):
    h, l, o, c, mins, dates, t = D["h"], D["l"], D["o"], D["c"], D["min"], D["date"], D["t"]
    rows = []
    starts = np.flatnonzero((mins == 570))
    for s0 in starts:
        rng = slice(s0, s0 + 15)
        if s0 + 160 >= len(c) or mins[s0 + 14] != 584:
            continue
        H, L = h[rng].max(), l[rng].min()
        width = (H - L) / L * 1e4
        if not 15 <= width <= 150:
            continue
        side = 0
        for k in range(s0 + 15, s0 + 90):                    # 9:45–11:00
            up, dn = h[k] >= H, l[k] <= L
            if up and dn:
                break                                        # both sides within one minute — skip
            if up or dn:
                side = 1 if up else -1
                e = max(o[k], H) if up else min(o[k], L)
                stop = L if up else H
                break
        if not side:
            continue
        R = abs(e - stop)
        T = e + side * 2 * R
        res, ex = None, "time"
        for j in range(k, s0 + 150):                         # until 12:00
            hit_stop = (l[j] <= stop) if side > 0 else (h[j] >= stop)
            hit_tp = j > k and ((h[j] >= T) if side > 0 else (l[j] <= T))
            if hit_stop:
                res, ex = -1.0, "stop"; break
            if hit_tp:
                res, ex = 2.0, "tp"; break
        if res is None:
            j = s0 + 150
            res = (c[j] - e) * side / R
        bp_cost = 5.5 + (1.8 if ex == "tp" else 5.5)
        cR = bp_cost * 1e-4 * e / R
        rows.append(dict(sym=sym, t=int(t[k]), day=int(t[k] // 86_400_000), side=side, width=width, gross=res, net=res - cR, costR=cR))
    return pd.DataFrame(rows)


# ------------------------------------------------------------ B · funding before settlement
def funding_pre(D, sym, F):
    t, c = D["t"], D["c"]
    pos = {int(x): i for i, x in enumerate(t)}
    rows = []
    for ts, rate in zip(F.t.to_numpy(), F.rate.to_numpy()):
        T = int(ts // 60000 * 60000)
        if T % (8 * 3_600_000) != 0:
            continue
        i1, i0 = pos.get(T - 60000), pos.get(T - 61 * 60000)
        if i0 is None or i1 is None:
            continue
        side = -1 if rate >= 0.0003 else 1 if rate <= -0.0001 else 0
        if not side:
            continue
        g = side * (c[i1] / c[i0] - 1) * 1e4
        rows.append(dict(sym=sym, t=T, day=T // 86_400_000, side=side, rate=rate, gross=g, net9=g - 9, net4=g - 4))
    return pd.DataFrame(rows)


# ------------------------------------------------------------ C · last-half-hour US momentum
def eod_mom(D, sym):
    t, c, mins = D["t"], D["c"], D["min"]
    rows = []
    for s0 in np.flatnonzero(mins == 570):
        i1, i2 = s0 + 360, s0 + 390                           # 15:30 and 16:00
        if i2 >= len(c) or mins[i1] != 930 or mins[i2] != 960:
            continue
        r1 = c[i1 - 1] / c[s0 - 1] - 1
        side = 1 if r1 > 0 else -1
        g = side * (c[i2 - 1] / c[i1 - 1] - 1) * 1e4
        rows.append(dict(sym=sym, t=int(t[i1]), day=int(t[i1] // 86_400_000), side=side, r1=r1, gross=g, net9=g - 9, net4=g - 4))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    Ds = load()
    F = bu.funding()
    per = lambda d: (("2023–24", d.t < SPLIT), ("2025–26", d.t >= SPLIT))

    A = pd.concat([orb(Ds[s], s) for s in SYMS])
    print("== A · US opening ORB (range 9:30–9:45 NY), stop — the other side, 2R target, exit 12:00")
    print(f"  median range width {A.width.median():.0f} bp · median costs {A.costR.median():.2f}R")
    for s in SYMS + ("BTC+ETH",):
        q0 = A if s == "BTC+ETH" else A[A.sym == s]
        for pn, pm in per(q0):
            q = q0[pm]
            print(f"  {s:<8}{pn}  before costs {summary(q, 'gross', 1)} | after costs {summary(q, 'net', 1)}")

    B = pd.concat([funding_pre(Ds[s], s, F[F.sym == s]) for s in SYMS])
    print("\n== B · funding: position against the payers 60 minutes before settlement (bp per trade)")
    for nm, m_ in (("short at a rate ≥ 0.03%", B.side < 0), ("long at a rate ≤ −0.01%", B.side > 0)):
        for pn, pm in per(B):
            q = B[pm & m_]
            print(f"  {nm:<26}{pn}  before costs {summary(q, 'gross')} | 9 bp {summary(q, 'net9')} | 4 bp {summary(q, 'net4')}")

    C = pd.concat([eod_mom(Ds[s], s) for s in SYMS])
    print("\n== C · last-half-hour US momentum (bp per trade)")
    for s in SYMS:
        for pn, pm in per(C):
            q = C[pm & (C.sym == s)]
            print(f"  {s:<4}{pn}  before costs {summary(q, 'gross')} | 9 bp {summary(q, 'net9')} | 4 bp {summary(q, 'net4')}")
    big = C[C.r1.abs() >= C.r1.abs().quantile(0.75)]
    for pn, pm in per(big):
        q = big[pm]
        print(f"  strong days only (|move| in the top 25%) {pn}: before costs {summary(q, 'gross')} | 9 bp {summary(q, 'net9')}")
