"""
29 · Crypto orderflow scalping: BTC and ETH (Binance USDⓈ-M), 14:30–17:30 CET window, weekdays only.
Run:  python models/29-crypto-orderflow/model.py

Data: every trade (aggTrades) → per-minute footprint and "bubbles" (large aggressive orders), qm/binance_data.py.
Minute delta (aggressive buys − sells) is also in Binance 1m bars, so delta ideas are also tested
on 2023–2026; the per-level footprint and bubbles cover one year, 12.2025–11.2026.
Threshold search — first half (before 2026-06-01), validation — second half. Everything in long terms, short mirrored.

A · ABSORPTION AT A LEVEL. Levels: VWAP −2σ (VWAP from 00:00 UTC), POC / VAL / low of the prior UTC day.
    Touch: minute i trades through the level. Variants (the same touches):
      A0 control   — market entry at the close of i+1 if i+1 closed above the level;
      A1 delta     — plus: delta of i < 0 (sellers hit), delta of i+1 > 0, low of i+1 ≥ low of i (delta flip);
      A2 footprint — on top of A1: sells in the two lowest levels of minute i ≥ k × mean level volume over 30 min
                     (absorption: heavy selling, price did not go lower).
    Stop — low of i − 0.1 ATR(1m); target 2R; time exit 30 min.
B · LARGE PRINTS WITH THE VWAP TREND. Uptrend: price above VWAP and VWAP up over 30 min. Bubble — an aggressive buy
    ≥ threshold (percentile of orders from $100K/$50K in the first half: 98 / 99.5). Limit at the bubble price for 15 minutes,
    stop 1 ATR(1m) below, target 2R. Control B0: the same limit at the close of a random minute in the same trend.
C · SWEEP + DELTA DIVERGENCE. Minute i broke the 60-minute high and closed back below it (for a short).
      C0 control    — market entry at the close of i;
      C1 divergence — plus: cumulative delta at i is no higher than at the old high's minute (price made a new high, buying did not).
    Stop — high of i + 0.1 ATR, target 2R, 30 min.
B-wide (added 26.11.2026, one predefined variant): the same, but a 5 ATR(1m) stop (15-minute scale),
    the limit lives 30 minutes, hold up to 120 minutes — so that fees cost ~0.1R rather than 0.5R.
Costs: market entry ~7 bp round trip, limit entry ~5 bp (Binance VIP 0, BNB discount).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_data as bn  # noqa: E402

_s = importlib.util.spec_from_file_location("m28_for_29", ROOT / "models/28-crypto-scalp/model.py")
m28 = importlib.util.module_from_spec(_s); _s.loader.exec_module(m28)
m22 = m28.m22
SYMS = ("BTC", "ETH")
OF0, OF1 = "2025-12-01", "2026-11-25"
HALF = pd.Timestamp("2026-06-01", tz="UTC").value // 10**6
SPLIT_K = m22.SPLIT                      # for delta-only ideas: 2023–24 / 2025–26
W0, W1 = 14 * 60 + 30, 17 * 60 + 30      # CET window
MKT, LIM = 7.0, 5.0


# ------------------------------------------------------------ shared helpers
def load():
    Ds = {}
    for s in SYMS:
        D = bn.as_D(s, np.load(ROOT / f"data-cache/BN_{s}_1m.npz")["a"])
        loc = pd.to_datetime(D["t"], unit="ms", utc=True).tz_convert("Europe/Berlin")
        D["wmin"] = (loc.hour * 60 + loc.minute).to_numpy()
        D["wd"] = loc.dayofweek.to_numpy()
        D["uday"] = D["t"] // 86_400_000
        D["vw"], D["sd"] = m28.vwap_utc(D)
        D["cvd"] = np.cumsum(D["delta"])
        D["win"] = (D["wmin"] >= W0) & (D["wmin"] < W1) & (D["wd"] < 5)
        Ds[s] = D
    return Ds


def walk(D, f, e, stop, T, max_bars):
    """Entry e at minute f (already filled). Stop before target; no target in the entry minute. → R before costs."""
    h, l, c = D["h"], D["l"], D["c"]
    R = e - stop
    for k in range(f, min(len(c), f + max_bars + 1)):
        if l[k] <= stop:
            return -1.0
        if k > f and h[k] >= e + T * R:
            return T
    k = min(len(c) - 1, f + max_bars)
    return (c[k] - e) / R


def mirror(D):
    """Short world: mirrored prices, delta with the opposite sign."""
    M = dict(D)
    M.update(o=-D["o"], h=-D["l"], l=-D["h"], c=-D["c"], vw=-D["vw"], delta=-D["delta"], cvd=-D["cvd"])
    return M


def stats(df, r):
    """r — result after costs; alongside — the same result before costs (what the idea itself is worth)."""
    st = m22.daystat(df, r)
    s = np.sort(r)
    gross = r + COST_NOW[0] * df.c1.to_numpy()
    return (f"n={len(df):>5} {m22.cell(st):>13}  before costs {np.mean(gross) if len(r) else np.nan:+.2f}R  win {np.mean(r > 0) if len(r) else np.nan:4.0%}  "
            f"without the top 5 {(s[:-5].mean() if len(s) > 5 else np.nan):+.2f}R  1 bp={np.median(df.c1) if len(df) else np.nan:.2f}R")


COST_NOW = [MKT]


# ------------------------------------------------------------ prior-day levels (profile from 1m bars)
def prev_day_levels(D, step):
    out = {}
    ud = D["uday"]
    days = np.unique(ud)
    for d in days:
        a_, b_ = np.searchsorted(ud, d - 1), np.searchsorted(ud, d)
        m = slice(a_, b_)
        if b_ - a_ < 600:
            continue
        tp = (D["h"][m] + D["l"][m] + D["c"][m]) / 3
        b = np.floor(tp / step).astype(np.int64)
        u, inv = np.unique(b, return_inverse=True)
        vol = np.bincount(inv, D["v"][m])
        poc = u[np.argmax(vol)]
        order = np.argsort(-vol)
        cum = np.cumsum(vol[order]) / vol.sum()
        va = u[order[: np.searchsorted(cum, 0.7) + 1]]
        out[d] = dict(poc=(poc + 0.5) * step, val=va.min() * step, vah=(va.max() + 1) * step,
                      lo=D["l"][m].min(), hi=D["h"][m].max())
    return out


# ------------------------------------------------------------ A · absorption at a level
def model_A(D, sym, OF=None, k_abs=1.5):
    step = bn.BIN[sym] * 5
    lv = prev_day_levels(D, step)
    rows = []
    for side in (1, -1):
        W = D if side > 0 else mirror(D)
        h, l, c, A, dl = W["h"], W["l"], W["c"], W["atr"], W["delta"]
        last_touch = {}
        for i in np.flatnonzero(D["win"])[:-1]:
            d = D["uday"][i]
            L = lv.get(d)
            if L is None or not np.isfinite(A[i]) or A[i] <= 0 or not np.isfinite(W["vw"][i]):
                continue
            levs = {"vwap-2σ": W["vw"][i] - 2 * D["sd"][i]}
            for k_, v in L.items():
                if side > 0 and k_ in ("poc", "val", "lo"):
                    levs[k_] = v
                if side < 0 and k_ in ("poc", "vah", "hi"):
                    levs[{"vah": "val", "hi": "lo"}.get(k_, k_)] = -v
            for name, x in levs.items():
                if not (l[i] <= x < h[i - 1] if i else False) or c[i - 1] < x:
                    continue                      # touch from above: the previous minute closed above, this one went through the level
                if last_touch.get((side, name), -99) >= i - 15:
                    continue
                last_touch[(side, name)] = i
                j = i + 1
                if c[j] <= x:
                    continue                      # A0: the next minute came back above the level
                e, stop = c[j], min(l[i], l[j]) - 0.1 * A[i]
                if e - stop <= 0:
                    continue
                flip = bool(dl[i] < 0 and dl[j] > 0 and l[j] >= l[i])
                absr = np.nan
                if OF is not None:
                    absr = absorption(OF, D["t"][i], side, i, D)
                rows.append(dict(sym=sym, side=side, t=int(D["t"][j]), day=int(d), lev=name, flip=flip, absr=absr,
                                 c1=1e-4 * abs(e) / (e - stop), R2=walk(W, j + 1, e, stop, 2.0, 30) if j + 1 < len(c) else np.nan,
                                 R1=walk(W, j + 1, e, stop, 1.0, 30) if j + 1 < len(c) else np.nan))
    return rows


def absorption(OF, t_min, side, i, D):
    """Sells (for shorts — buys) in the two extreme levels of the minute / mean level volume over the 30 minutes before it."""
    of = OF.get(int(D["uday"][i]))
    if of is None:
        return np.nan
    mi = np.searchsorted(of["m_t"], t_min)
    if mi >= len(of["m_t"]) or of["m_t"][mi] != t_min:
        return np.nan
    sel = of["f_min"] == mi
    if sel.sum() < 2:
        return np.nan
    lv, fs, fb = of["f_lvl"][sel], of["f_s"][sel], of["f_b"][sel]
    o = np.argsort(lv) if side > 0 else np.argsort(-lv)
    hit = (fs if side > 0 else fb)[o[:2]].sum()
    prev = (of["f_min"] >= mi - 30) & (of["f_min"] < mi)
    if prev.sum() < 10:
        return np.nan
    avg = (of["f_s"][prev] + of["f_b"][prev]).sum() / prev.sum()
    return hit / avg if avg > 0 else np.nan


# ------------------------------------------------------------ B · large prints with the VWAP trend
def model_B(D, sym, OF, q_usd, rng, k_stop=1.0, wait=15, hold=30):
    rows = []
    t2i = {int(t): k for k, t in enumerate(D["t"])}
    for side in (1, -1):
        W = D if side > 0 else mirror(D)
        h, l, c, A, vw = W["h"], W["l"], W["c"], W["atr"], W["vw"]
        trend = lambda i: c[i] > vw[i] and vw[i] > vw[i - 30]
        for d, of in OF.items():
            bt, bs, bp, bu = of["b_t"], of["b_side"], of["b_p"], of["b_usd"]
            pick = (bs == side) & (bu >= q_usd)
            used = -1
            for t_, p_ in zip(bt[pick], bp[pick] * side):
                i = t2i.get(int(t_ // 60000 * 60000))
                if i is None or i <= used or not D["win"][i] or not np.isfinite(A[i]) or A[i] <= 0 or not trend(i):
                    continue
                for kind, price, ii in (("bubble", p_, i), ("control", c[rng.integers(max(i - 60, 31), i + 1)], i)):
                    if kind == "control" and not trend(ii):
                        continue
                    stop = price - k_stop * A[i]
                    f = next((k for k in range(i + 1, min(i + wait + 1, len(c))) if l[k] < price), None)
                    r = np.nan if f is None else walk(W, f, price, stop, 2.0, hold)
                    rows.append(dict(sym=sym, side=side, t=int(D["t"][i]), day=int(d), kind=kind, R2=r, c1=1e-4 * abs(price) / (k_stop * A[i])))
                used = i + wait
    return rows


# ------------------------------------------------------------ C · sweep of the 60-minute high + delta divergence (1m bars, 2023–2026)
def model_C(D, sym):
    rows = []
    for side in (1, -1):
        W = D if side > 0 else mirror(D)      # side>0: sweep of the high → short; in the mirror — sweep of the low → long
        M = mirror(D) if side > 0 else D     # the trade's world (long)
        h, l, c, A, cvd = W["h"], W["l"], W["c"], W["atr"], W["cvd"]
        used = -1
        idx = np.flatnonzero(D["win"])
        for i in idx:
            if i < 61 or i <= used or not np.isfinite(A[i]) or A[i] <= 0:
                continue
            seg = h[i - 60:i]
            H = seg.max()
            if not (h[i] > H and c[i] < H):
                continue
            jH = i - 60 + int(np.argmax(seg))
            div = bool(cvd[i] <= cvd[jH])
            e, stop = c[i], h[i] + 0.1 * A[i]
            R = stop - e
            if R <= 0:
                continue
            rows.append(dict(sym=sym, side=-side, t=int(D["t"][i]), day=int(D["uday"][i]), div=div, c1=1e-4 * abs(e) / R,
                             R2=walk(M, i + 1, -e, -stop, 2.0, 30), R1=walk(M, i + 1, -e, -stop, 1.0, 30)))
            used = i + 5
    return rows


def of_days(sym):
    p = ROOT / "data-cache" / "bn_of" / sym
    out = {}
    for f in sorted(p.glob("*.npz")):
        d = dict(np.load(f))
        out[int(pd.Timestamp(f.stem, tz="UTC").value // 86_400_000_000_000)] = d
    return out


if __name__ == "__main__" and "--wide" not in sys.argv:
    Ds = load()
    OFs = {s: of_days(s) for s in SYMS}
    print("days with trades: " + ", ".join(f"{s} {len(OFs[s])}" for s in SYMS))

    # ---- C over the whole 1m history
    COST_NOW[0] = MKT
    C = pd.DataFrame([r for s in SYMS for r in model_C(Ds[s], s)])
    print("\n== C · sweep of the 60-min high/low and return, market entry, 2R / 1R target, 7 bp costs")
    for nm, mk in (("C0 control (any sweep)", C["div"] | ~C["div"]), ("C1 + delta divergence", C["div"]), ("no divergence", ~C["div"])):
        for per, pm in (("2023–24", C.t < SPLIT_K), ("2025–26", C.t >= SPLIT_K)):
            q = C[mk & pm]
            for tg in ("R2", "R1"):
                print(f"  {nm:<26} {per} target {tg[1]}R  {stats(q, q[tg].to_numpy() - MKT * q.c1.to_numpy())}")

    # ---- A: delta over the whole history, footprint over one year
    A_all = pd.DataFrame([r for s in SYMS for r in model_A(Ds[s], s, OFs[s])]).dropna(subset=["R2"])
    print("\n== A · level touch and return, market entry at the next minute's close, 2R target, 7 bp costs")
    for per, pm in (("2023–24", A_all.t < SPLIT_K), ("2025–26", A_all.t >= SPLIT_K)):
        for nm, mk in (("A0 control", A_all.flip | ~A_all.flip), ("A1 + delta flip", A_all.flip)):
            q = A_all[pm & mk]
            print(f"  {nm:<22} {per}  {stats(q, q.R2.to_numpy() - MKT * q.c1.to_numpy())}")
    print("  by level (A1, all years):")
    for lvn, g in A_all[A_all.flip].groupby("lev"):
        print(f"    {lvn:<9} {stats(g, g.R2.to_numpy() - MKT * g.c1.to_numpy())}")
    yr = A_all[A_all.absr.notna()]
    if len(yr) > 50:
        first = yr[yr.t < HALF]
        cuts = {k: np.nanpercentile(first.absr, k) for k in (50, 75, 90)}
        print(f"\n  A2 footprint (one year of trades). Absorption thresholds from the first half: " + ", ".join(f"p{k}={v:.2f}" for k, v in cuts.items()))
        for per, pm in (("search 12.25–05.26", yr.t < HALF), ("validation 06–11.26", yr.t >= HALF)):
            q0 = yr[pm]
            print(f"   {per}:")
            print(f"    A0 control               {stats(q0, q0.R2.to_numpy() - MKT * q0.c1.to_numpy())}")
            q1 = q0[q0.flip]
            print(f"    A1 delta flip            {stats(q1, q1.R2.to_numpy() - MKT * q1.c1.to_numpy())}")
            for k, v in cuts.items():
                q2 = q1[q1.absr >= v]
                print(f"    A2 + absorption ≥ p{k:<3}  {stats(q2, q2.R2.to_numpy() - MKT * q2.c1.to_numpy())}")

    # ---- B: bubbles
    print("\n== B · large prints with the VWAP trend: limit at the bubble price, 1 ATR stop, 2R target, 5 bp costs")
    rng = np.random.default_rng(29)
    for s in SYMS:
        sizes = np.concatenate([of["b_usd"][of["b_t"] < HALF] for of in OFs[s].values()]) if OFs[s] else np.array([])
        if not len(sizes):
            continue
        for pc in (98.0, 99.5):
            q_usd = np.percentile(sizes, pc)
            B = pd.DataFrame(model_B(Ds[s], s, OFs[s], q_usd, rng))
            if B.empty:
                continue
            for per, pm in (("search", B.t < HALF), ("validation", B.t >= HALF)):
                for kind in ("bubble", "control"):
                    q = B[pm & (B.kind == kind)].dropna(subset=["R2"])
                    if len(q):
                        print(f"  {s} p{pc} (≥ ${q_usd / 1e6:.2f}M) {per:<9} {kind:<9} {stats(q, q.R2.to_numpy() - LIM * q.c1.to_numpy())}")


def wide_B():
    Ds = load()
    print("\n== B-wide · large prints, 5 ATR(1m) stop, 30-min limit, 120-min hold, 2R target, 5 bp costs")
    COST_NOW[0] = LIM
    rng = np.random.default_rng(29)
    allr = []
    for s in SYMS:
        OF = of_days(s)
        sizes = np.concatenate([of["b_usd"][of["b_t"] < HALF] for of in OF.values()])
        for pc in (98.0, 99.5):
            q_usd = np.percentile(sizes, pc)
            B = pd.DataFrame(model_B(Ds[s], s, OF, q_usd, rng, k_stop=5.0, wait=30, hold=120)).dropna(subset=["R2"])
            B["pc"] = pc
            allr.append(B)
            for per, pm in (("search", B.t < HALF), ("validation", B.t >= HALF)):
                for kind in ("bubble", "control"):
                    q = B[pm & (B.kind == kind)]
                    print(f"  {s} p{pc} (≥ ${q_usd / 1e6:.2f}M) {per:<9} {kind:<9} {stats(q, q.R2.to_numpy() - LIM * q.c1.to_numpy())}")
    B = pd.concat(allr)
    q = B[(B.kind == "bubble") & (B.pc == 98.0)].sort_values("t")
    r = q.R2.to_numpy() - LIM * q.c1.to_numpy()
    eq = np.cumsum(r) * 0.5
    mon = pd.to_datetime(q.t, unit="ms").dt.strftime("%Y-%m").to_numpy()
    print("  bubbles p98, both coins, 0.5% risk: account " + f"{eq[-1]:+.1f}% · drawdown {(eq - np.maximum.accumulate(np.maximum(eq, 0))).min():.1f}% · by month: "
          + " ".join(f"{m[2:]}:{r[mon == m].mean():+.2f}" for m in sorted(set(mon))))


if __name__ == "__main__" and "--wide" in sys.argv:
    wide_B()
    sys.exit(0)
