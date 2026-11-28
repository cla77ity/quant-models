"""
28 · The intraday scalping models on crypto: BTC and ETH (Binance USDⓈ-M), 14:30–17:30 CET window.
Run:  python models/28-crypto-scalp/model.py

Window = 8:30–11:30 New York (matches 14:30–17:30 CET except for 2–3 weeks a year around the DST switch).
Ported without rule changes:
    • model 13 — VWAP reversion: VWAP and σ from 00:00 UTC (as the TradingView session VWAP on crypto), a minute beyond ±2σ,
      the next one back inside → market entry, stop beyond the extreme + 0.1 ATR, target — VWAP (≥ 1R), 60 minutes;
    • model 25 — 5m impulse, limit at 0.618, ≥ 1 CE confluence, 4H trend, stop under 0.79, 2R / 3R targets;
    • model 27 A — 5m impulse, 1m OB/RB in 0.618–0.705, limit at the proximal edge, stop beyond the distal, 3R / liq. ≥ 3R targets.
Binance costs (VIP 0, BNB discount): maker 0.018%, taker 0.045%. Model 13 enters at market: ~7 bp round trip;
25 and 27 enter with limits: ~5 bp (maker entry, maker exit at the target / taker at the stop + slippage).
Search — 2023–2024, validation — 2025–2026.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_data as bn  # noqa: E402
from qm.scalp import simulate  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


m25 = _load("m25_for_28", "models/25-ote-impulse-conf/model.py")
m27 = _load("m27_for_28", "models/27-ote5m-1m-trigger/model.py")
m22, m19 = m25.m22, m25.m19
KZ0, KZ1 = 510, 690                     # 8:30–11:30 NY
m25.KZ0, m25.KZ1 = KZ0, KZ1
m27.KZ0, m27.KZ1 = KZ0, KZ1
SYMS = ("BTC", "ETH")
SPLIT = m22.SPLIT
COST_LIMIT, COST_MKT = 5.0, 7.0


def data():
    out = {}
    for s in SYMS:
        a = bn.klines_1m(s) if not (ROOT / f"data-cache/BN_{s}_1m.npz").exists() else np.load(ROOT / f"data-cache/BN_{s}_1m.npz")["a"]
        out[s] = bn.as_D(s, a)
    return out


# ------------------------------------------------------------ 13 · VWAP from 00:00 UTC
def vwap_utc(D):
    tp = (D["h"] + D["l"] + D["c"]) / 3
    day = D["t"] // 86_400_000
    v = D["v"]
    new = np.concatenate([[True], day[1:] != day[:-1]])
    g = np.cumsum(new) - 1
    pv = tp * v; pv2 = tp * tp * v
    cs = lambda x: x.cumsum() - np.concatenate([[0], x.cumsum()])[np.flatnonzero(new)][g]
    VV, PV, PV2 = cs(v), cs(pv), cs(pv2)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = PV / VV
        sd = np.sqrt(np.maximum(PV2 / VV - m * m, 0))
    return m, sd


def sig13(D, k=2.0, min_T=1.0, max_bars=60):
    vw, sd = D.setdefault("_vw", vwap_utc(D))
    h, l, c, atr, mins = D["h"], D["l"], D["c"], D["atr"], D["min"]
    out, ext, rs = [], None, 0
    for i in np.flatnonzero((mins >= KZ0 - 30) & (mins < KZ1)):
        if not (np.isfinite(vw[i]) and sd[i] > 0):
            rs = 0; continue
        up, dn = vw[i] + k * sd[i], vw[i] - k * sd[i]
        side = 1 if c[i] > up else -1 if c[i] < dn else 0
        if side:
            ext = (max(ext, h[i]) if side == 1 else min(ext, l[i])) if side == rs else (h[i] if side == 1 else l[i])
            rs = side; continue
        if rs and mins[i] >= KZ0 and np.isfinite(atr[i]):
            d = -rs
            stop = ext - d * 0.1 * atr[i]
            R = abs(c[i] - stop)
            if R > 0 and (vw[i] - c[i]) * d >= min_T * R:
                out.append(dict(i=i, dir=d, stop=stop, target=vw[i], max_bars=max_bars))
        rs = 0
    return out


# ------------------------------------------------------------ 25 / 27 via their own code
def rows25(Ds):
    p = ROOT / "data-cache" / "crypto28_m25.pkl"
    if p.exists():
        return pd.read_pickle(p)
    rs = []
    for s, D in Ds.items():
        for side in (1, -1):
            rs += m25.collect(m19.world(D, side), s)
            print(f"  25 · {s} {'long' if side > 0 else 'short'}: {len(rs)}", flush=True)
    df = pd.DataFrame(rs); df.to_pickle(p)
    return df


def rows27(Ds):
    p = ROOT / "data-cache" / "crypto28_m27.pkl"
    if p.exists():
        return pd.read_pickle(p)
    rs = []
    for s, D in Ds.items():
        for side in (1, -1):
            rs += m27.collect(m19.world(D, side), s)
            print(f"  27 · {s} {'long' if side > 0 else 'short'}: {len(rs)}", flush=True)
    df = pd.DataFrame(rs); df.to_pickle(p)
    return df


def res(df, T, bp):
    T = np.broadcast_to(np.asarray(T, float), (len(df),))
    win = df["mfe"].to_numpy() >= T
    r = np.where(win, T, np.where(df["stopped"].to_numpy(), -1.0, df["endR"].to_numpy()))
    return r - bp * df["c1"].to_numpy()


def line(name, df, r):
    st = m22.daystat(df, r)
    yrs = pd.to_datetime(df.t, unit="ms").dt.year.to_numpy()
    by = " ".join(f"{y}:{r[yrs == y].mean():+.2f}" for y in sorted(set(yrs)))
    s = np.sort(r)
    return (f"  {name:<34} n={len(df):>4} {m22.cell(st):>13}  win {np.mean(r > 0):4.0%}  without the top 5 {s[:-5].mean() if len(s) > 5 else np.nan:+.2f}R | {by}")


if __name__ == "__main__":
    Ds = data()
    per = lambda d: {f"{s} {a}": (d.sym == s) & ((d.t < SPLIT) if a == "2023–24" else (d.t >= SPLIT)) for s in SYMS for a in ("2023–24", "2025–26")}

    print("\n== 13 · VWAP reversion (market entry), mean R (t by day); costs 0 / 4 / 7 bp")
    for k_ in (2.0, 2.5):
        for cost in (0.0, 4.0, 7.0):
            tr = pd.DataFrame([t for D in Ds.values() for t in simulate(D, sig13(D, k=k_), cost)])
            tr["day"] = pd.to_datetime(tr.t, unit="ms").dt.date
            for pn, mk in per(tr).items():
                q = tr[mk]
                print(f"  ±{k_}σ · {cost:.0f} bp · {pn:<12} n={len(q):>4} {m22.cell(m22.daystat(q, q.res.to_numpy())):>13}  "
                      f"median stop {np.median(q.R):.1f}$  1 bp = {np.median(q.cost / max(cost, 1e-9)) if cost else 0:.2f}R")

    d25 = m25.view(rows25(Ds), "79")
    d25 = d25[d25.tr4h]
    print(f"\n== 25 · limit 0.618 + confluence, 4H trend, stop under 0.79 · costs {COST_LIMIT:.0f} bp (and 0 for comparison)")
    print(f"  cost of 1 bp in R: median {d25.c1.median():.2f}R · median stop BTC {d25[d25.sym == 'BTC'].R.median():.0f}$, ETH {d25[d25.sym == 'ETH'].R.median():.1f}$")
    for tg in (2, 3):
        for bp in (0.0, COST_LIMIT):
            for pn, mk in per(d25).items():
                q = d25[mk]
                print(line(f"target {tg}R · {bp:.0f} bp · {pn}", q, res(q, tg, bp)))

    d27 = rows27(Ds)
    d27 = d27[d27.variant == "A"]
    print(f"\n== 27 A · 1m OB/RB in 0.618–0.705, limit at the edge · costs {COST_LIMIT:.0f} bp (and 0)")
    print(f"  cost of 1 bp in R: median {d27.c1.median():.2f}R · median stop BTC {d27[d27.sym == 'BTC'].R.median():.0f}$, ETH {d27[d27.sym == 'ETH'].R.median():.1f}$")
    for tg, nm in ((3.0, "3R"), ("liq3", "liq.≥3R")):
        for bp in (0.0, COST_LIMIT):
            for pn, mk in per(d27).items():
                q = d27[mk]
                T = q["liq3"].to_numpy() if tg == "liq3" else tg
                print(line(f"target {nm} · {bp:.0f} bp · {pn}", q, res(q, T, bp)))
    wk = (Ds["BTC"]["t"][-1] - Ds["BTC"]["t"][0]) / 1000 / 86400 / 7
    print(f"\n  trades per week per coin: 25 — {len(d25) / wk / 2:.1f}, 27A — {len(d27) / wk / 2:.1f}")
