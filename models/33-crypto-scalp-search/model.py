"""
33 · Crypto scalp search, round 2: three ideas where the move is clearly larger than the fees. Hyperliquid fees (base tier):
maker 1.5 bp, taker 4.5 bp + 1 bp slippage on market orders → 7–11 bp round trip.
Run:  python models/33-crypto-scalp-search/model.py

A · CME GAP. The CME BTC future closes on Friday 16:00 Chicago and reopens on Sunday 17:00. Price moves over
    the weekend — the "gap". Common belief: the gap almost always fills. Rule: at the CME open,
    gap ≥ 1% → market position toward the Friday close; target — the Friday close; stop — the gap size
    the other way (1R = gap, target 1R); time exit — Wednesday 16:00 Chicago. BTC and ETH hourly candles since 2021.
B · 5-MINUTE OI FLUSH. A 5m bar fell ≤ −3σ (σ over 30 days), and open interest fell more during it than in 99%
    of 5m bars over the prior 30 days → long liquidations → market long at the close, exit after 30 / 60 / 120 min.
    Mirrored for shorts. Control — the same candles without an OI drop. BTC, ETH, SOL, 2023–2026.
C · BTC LEADS ALTS. A BTC minute ≥ 4σ (σ over a day), and the alt moved less than half of its "due" move in the same minute
    (1-day beta to BTC × BTC move) → alt entry in BTC's direction at the close, exit after 5 / 15 minutes.
    Control — the alt already caught up. ETH, SOL, DOGE, 2023–2026.
Periods: A — 2021–2023 and 2024–2026; B, C — 2023–2024 and 2025–2026.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_universe as bu  # noqa: E402

_s = importlib.util.spec_from_file_location("m31_for_33", ROOT / "models/31-crypto-oi-flush/model.py")
m31 = importlib.util.module_from_spec(_s); _s.loader.exec_module(m31)

TK, MK, SL = 4.5, 1.5, 1.0
RT = 2 * (TK + SL)                                        # market round trip: 11 bp
DAY = 86_400_000


def st(df, col, by="day"):
    if len(df) < 20:
        return f"n={len(df):>5}            —"
    g = df.groupby(["sym", by])[col].sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0.0
    return f"n={len(df):>5} {df[col].mean():+8.2f} (t {t:+.1f}) win {np.mean(df[col] > 0):.0%}"


# ------------------------------------------------------------ A · CME gap
def cme_gaps(sym):
    k = m31.hourly(sym)
    t = k.t.to_numpy(); o = k.o.to_numpy(); h = k.h.to_numpy(); l = k.l.to_numpy(); c = k.c.to_numpy()
    loc = pd.to_datetime(t, unit="ms", utc=True).tz_convert("America/Chicago")
    wd, hr = loc.dayofweek.to_numpy(), loc.hour.to_numpy()
    rows = []
    fri = np.flatnonzero((wd == 4) & (hr == 15))                         # the 15:00–16:00 candle → CME close
    for i in fri:
        F = c[i]
        j = next((x for x in range(i + 1, min(i + 60, len(t))) if wd[x] == 6 and hr[x] == 17), None)
        if j is None:
            continue
        e = o[j]
        gap = e / F - 1
        if abs(gap) < 0.01:
            continue
        side = -1 if gap > 0 else 1                                      # toward the Friday close
        R = abs(e - F)
        stop = e - side * R
        end = next((x for x in range(j, min(j + 120, len(t))) if wd[x] == 2 and hr[x] == 16), min(j + 70, len(t) - 1))
        res, ex = None, "time"
        for x in range(j, end + 1):
            hit_s = (l[x] <= stop) if side > 0 else (h[x] >= stop)
            hit_t = (h[x] >= F) if side > 0 else (l[x] <= F)
            if hit_s:
                res, ex = -1.0, "stop"; break
            if hit_t:
                res, ex = 1.0, "fill"; break
        if res is None:
            res = (c[end] - e) * side / R
        filled_ever = bool(((l[j:j + 24 * 30] <= F) if side > 0 else (h[j:j + 24 * 30] >= F)).any())
        cost = (TK + SL + (MK if ex == "fill" else TK + SL)) * 1e-4 * e / R
        rows.append(dict(sym=sym, t=int(t[j]), wk=int(t[j] // (7 * DAY)), gap=gap * 100, gross=res, net=res - cost, costR=cost, ex=ex, ever=filled_ever))
    return pd.DataFrame(rows)


# ------------------------------------------------------------ data for B and C
def m1(sym):
    a = np.load(ROOT / f"data-cache/BN_{sym}_1m.npz")["a"]
    return pd.DataFrame(a[:, :6], columns=["t", "o", "h", "l", "c", "v"]).astype({"t": "int64"}).set_index("t")


# ------------------------------------------------------------ B · 5-minute OI flush
def oi_flush5(sym):
    k = m1(sym)
    b = k.groupby(k.index // 300_000 * 300_000).agg(o=("o", "first"), c=("c", "last"))
    met = bu.metrics(sym).set_index("t")["sum_open_interest"]
    met = met[~met.index.duplicated()]
    oi_end = met.reindex(b.index + 300_000).to_numpy()
    oi_start = met.reindex(b.index).to_numpy()
    df = pd.DataFrame({"c": b.c.to_numpy(), "r": np.log(b.c / b.o).to_numpy(), "doi": np.log(oi_end / oi_start)}, index=b.index)
    n30 = 288 * 30
    df["sd"] = df.r.rolling(n30, min_periods=n30 // 2).std().shift(1)
    df["q1"] = df.doi.rolling(n30, min_periods=n30 // 2).quantile(0.01).shift(1)
    df["q50"] = df.doi.rolling(n30, min_periods=n30 // 2).median().shift(1)
    for H in (6, 12, 24):
        df[f"f{H}"] = np.log(df.c.shift(-H) / df.c)
    rows = []
    for side, cond in ((1, df.r <= -3 * df.sd), (-1, df.r >= 3 * df.sd)):
        e = df[cond & df.sd.notna() & df.q1.notna() & df.doi.notna()]
        last = -10**18
        for t, x in e.iterrows():
            if t - last < 2 * 3_600_000:
                continue
            last = t
            kind = "flush" if x.doi <= x.q1 else "control" if x.doi > x.q50 else None
            if kind is None:
                continue
            rows.append(dict(sym=sym, t=int(t), day=int(t // DAY), side=side, kind=kind,
                             **{f"R{H * 5}": side * x[f"f{H}"] * 1e4 for H in (6, 12, 24)}))
    return pd.DataFrame(rows).dropna()


# ------------------------------------------------------------ C · BTC leads alts
def lead_lag(alt, btc):
    a = m1(alt)
    idx = btc.index.intersection(a.index)
    rb = np.log(btc.c / btc.o).reindex(idx)
    ra = np.log(a.c / a.o).reindex(idx)
    sd = rb.rolling(1440, min_periods=720).std().shift(1)
    cov = (rb * ra).rolling(1440, min_periods=720).mean() - rb.rolling(1440, min_periods=720).mean() * ra.rolling(1440, min_periods=720).mean()
    beta = (cov / rb.rolling(1440, min_periods=720).var()).shift(1)
    ca = a.c.reindex(idx)
    f5, f15 = np.log(ca.shift(-5) / ca), np.log(ca.shift(-15) / ca)
    big = (rb.abs() >= 4 * sd) & sd.notna() & beta.notna()
    rows, last = [], -10**18
    for t in rb.index[big.to_numpy()]:
        if t - last < 30 * 60_000:
            continue
        last = t
        side = 1 if rb[t] > 0 else -1
        need = beta[t] * rb[t]
        if not np.isfinite(need) or need * side <= 0:
            continue
        frac = ra[t] / need
        kind = "lagged" if frac < 0.5 else "caught up" if frac >= 1.0 else None
        if kind is None:
            continue
        rows.append(dict(sym=alt, t=int(t), day=int(t // DAY), kind=kind, R5=side * f5[t] * 1e4, R15=side * f15[t] * 1e4))
    return pd.DataFrame(rows).dropna()


if __name__ == "__main__":
    SPLIT_A = pd.Timestamp("2024-01-01", tz="UTC").value // 10**6
    SPLIT = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6

    A = pd.concat([cme_gaps(s) for s in ("BTC", "ETH")])
    print(f"== A · CME gap ≥ 1%: entry at the CME open toward the Friday close, 1R = gap, 1R target, exit on Wednesday")
    print(f"  gaps: {len(A)} · filled by Wednesday: {(A.ex == 'fill').mean():.0%} · filled at any time within 30 days: {A.ever.mean():.0%} · "
          f"median costs {A.costR.median():.2f}R")
    for s in ("BTC", "ETH"):
        for pn, pm in (("2021–23", A.t < SPLIT_A), ("2024–26", A.t >= SPLIT_A)):
            q = A[pm & (A.sym == s)]
            print(f"  {s} {pn}  before costs {st(q, 'gross', 'wk')}R | after costs {st(q, 'net', 'wk')}R")
    for lo, hi in ((1, 2), (2, 4), (4, 99)):
        q = A[(A.gap.abs() >= lo) & (A.gap.abs() < hi)]
        print(f"  gap {lo}–{hi if hi < 99 else '…'}%: n={len(q)} filled by Wednesday {(q.ex == 'fill').mean():.0%}, after costs {q.net.mean():+.2f}R")

    print(f"\n== B · 5-minute OI flush → rebound (bp per trade, market round trip {RT:.0f} bp)")
    B = pd.concat([oi_flush5(s) for s in ("BTC", "ETH", "SOL")])
    for col in ("R30", "R60", "R120"):
        B[col + "n"] = B[col] - RT
    for side, nm in ((1, "long after a long flush"), (-1, "short after a short flush")):
        for pn, pm in (("2023–24", B.t < SPLIT), ("2025–26", B.t >= SPLIT)):
            for kind in ("flush", "control"):
                q = B[pm & (B.side == side) & (B.kind == kind)]
                print(f"  {nm:<26}{pn} {kind:<9} " + " | ".join(f"{c[1:]}min {st(q, c + 'n')}" for c in ("R30", "R60", "R120")))

    print(f"\n== C · BTC leads alts: BTC minute ≥ 4σ (bp per alt trade, round trip {RT:.0f} bp)")
    btc = m1("BTC")
    C = pd.concat([lead_lag(a, btc) for a in ("ETH", "SOL", "DOGE")])
    for col in ("R5", "R15"):
        C[col + "n"] = C[col] - RT
    for a in ("ETH", "SOL", "DOGE"):
        for pn, pm in (("2023–24", C.t < SPLIT), ("2025–26", C.t >= SPLIT)):
            for kind in ("lagged", "caught up"):
                q = C[pm & (C.sym == a) & (C.kind == kind)]
                print(f"  {a:<5}{pn} {kind:<9} 5min before costs {q.R5.mean() if len(q) else np.nan:+6.1f} → {st(q, 'R5n')} | 15min before costs {q.R15.mean() if len(q) else np.nan:+6.1f} → {st(q, 'R15n')}")
