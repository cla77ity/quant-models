"""
22 · OTE + entry trigger: factor study (which parts of the ICT toolkit actually carry expectancy).
Run:  python models/22-ote-factors/model.py           — stage 1: search on NQ 2023–2024
         python models/22-ote-factors/model.py check     — stage 2: validation of the chosen rule on 2025–2026 and ES

How "discount" (OTE) is measured: wave = lowest low O → highest high X (1m, 60-minute window, X − O ≥ 2 ATR).
Pullback level f = (X − price) / (X − O):  0 — wave high, 0.5 — midpoint (equilibrium), 1 — wave low.
Discount = f > 0.5; OTE = 0.618…0.79; deeper than 0.79 — "deep". For shorts everything is mirrored (from the wave high down to the low).

Collection (wide bounds, so there is something to compare):
    • NY AM 9:30–11:00, NQ and ES, both sides;
    • triggers anywhere in the wave: OB (bearish candle, zone high…low), RB (lower wick ≥ 50%, zone body bottom…low),
      FVG (gap, zone top…bottom); limit at the PROXIMAL edge, stop beyond the DISTAL edge; proximal edge in 0.5…0.886;
    • a limit fills only if price traded through it; each trigger is used once.
For each trade one pass over the minutes gives the MFE before the stop → the result for any target (1R, 2R, 3R, wave high,
liquidity). Stop and target in the same minute = stop. Time exit — 15:55.
Tags: Fibonacci depth, trigger type, CE confluence (5m/15m/1H/4H), 15m/1H/4H trend, 1H/4H discount, sweep at the wave low,
structure break by the wave (MSS), wave and stop size in ATR, entry time, minutes since the high.
Statistics by day: trades of one day are dependent, so t is computed on daily means (not inflated).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m21_for_22", ROOT / "models/21-ote-nq-ny/model.py")
m21 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m21)
m20, m19 = m21.m20, m21.m19
KZ0, KZ1 = 570, 660
SPLIT = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
BP = 0.25


def collect(W, sym):
    P = m21.prepare(W)
    P20 = P["P20"]
    P19 = P20["P19"]
    h, l, o, c, atr, mins, t = W["h"], W["l"], W["o"], W["c"], W["atr"], W["min"], W["t"]
    ph = P20["E"]["1m"]["ph"]
    N = len(c)
    out = []
    for d, ix in sorted(P["days"].items()):
        seen = set()
        for j in ix:
            if j + 1 >= N or not (KZ0 - 1 <= mins[j] < KZ1 - 1) or j < 60:
                continue
            A = atr[j]
            if not np.isfinite(A) or A <= 0:
                continue
            a = j - 60
            iX = a + int(np.argmax(h[a:j + 1]))
            if iX == j or iX <= a:
                continue
            iO = a + int(np.argmin(l[a:iX + 1]))
            if iO == iX:
                continue
            X, O = h[iX], l[iO]
            s = X - O
            if s < 2 * A:
                continue
            pb = l[iX + 1:j + 1].min()
            if pb < X - 0.886 * s:
                continue
            f = j + 1
            if h[f] > X:
                continue
            k = np.arange(iO, iX + 1)
            bl = np.minimum(o[k], c[k])
            rg = h[k] - l[k]
            trig = [("OB", kk, h[kk], l[kk]) for kk in k[c[k] < o[k]]]
            trig += [("RB", kk, b_, l[kk]) for kk, b_ in zip(k[(rg > 0) & (bl - l[k] >= 0.5 * rg)], bl[(rg > 0) & (bl - l[k] >= 0.5 * rg)])]
            trig += [("FVG", kk, l[kk], h[kk - 2]) for kk in k[2:] if l[kk] > h[kk - 2] and kk - 2 >= iO]
            for kind, kk, prox, far in trig:
                lv = (X - prox) / s
                if not (0.5 <= lv <= 0.886) or prox >= pb or far >= prox or (kind, kk) in seen:
                    continue
                R = prox - far
                if R < 1e-4 * abs(prox) or not (l[f] < prox):
                    continue
                seen.add((kind, kk))
                # --- tags
                w = 0.25 * R
                zs = m19.active(P19, j, t[j], far - w, prox + w)
                tfs = {z[1] for z in zs}
                r_ = np.searchsorted(ph, iO) - 1
                while r_ >= 0 and ph[r_] + 2 > iO:
                    r_ -= 1
                mss = bool(r_ >= 0 and ph[r_] >= iO - 120 and X > h[ph[r_]])
                disc = {}
                for tf in ("1h", "4h"):
                    Hd = P20["H"][tf]
                    kb = Hd["B"]["closed"][f]
                    lo_, hi_ = Hd["eq_lo"][kb], Hd["eq_hi"][kb]
                    disc[tf] = bool(np.isfinite(lo_) and prox < (lo_ + hi_) / 2)
                tg = m21.targets(W, P, f, prox, X, d)
                # --- one pass: MFE before the stop
                mfe, stopped, endR, q = 0.0, False, None, f
                while q < N:
                    if l[q] <= far:
                        stopped = True; break
                    if q > f:
                        mfe = max(mfe, (h[q] - prox) / R)
                        if 955 <= mins[q] < 1200:
                            endR = (c[q] - prox) / R; break
                    q += 1
                out.append(dict(sym=sym, side=W["side"], t=int(t[f]), day=d, kind=kind, lv=lv, R=R, stopA=R / A, legA=s / A,
                                age=j - iX, minute=int(mins[f]), conf=len(tfs), conf_htf=bool(tfs & {"1h", "4h"}),
                                tr15=m21.trend_at(P["H15"], f), tr1h=m21.trend_at(P20["H"]["1h"], f), tr4h=m21.trend_at(P20["H"]["4h"], f),
                                disc1h=disc["1h"], disc4h=disc["4h"], swept=m21.swept_at(W, P, iO, O, d) is not None, mss=mss,
                                c1=1e-4 * abs(prox) / R, mfe=mfe, stopped=stopped, endR=endR if endR is not None else (c[min(q, N - 1)] - prox) / R,
                                XR=(X - prox) / R, liqR=((tg[0] - prox) / R) if tg else np.nan))
    return out


def load_all():
    from qm import duka
    rows = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            W = m19.world(D, side)
            rows += collect(W, sym)
            print(f"  {sym} {'long' if side > 0 else 'short'}: {len(rows)} entries total", flush=True)
    return pd.DataFrame(rows)


def outcome(df, tgt):
    """Result in R before costs for target tgt: a number (R), 'leg' (wave high), 'liq' (liquidity, but ≥ 2R)."""
    if tgt == "leg":
        T = df["XR"].to_numpy()
    elif tgt == "liq":
        T = np.fmax(np.nan_to_num(df["liqR"].to_numpy(), nan=2.0), 2.0)
    else:
        T = np.full(len(df), float(tgt))
    win = df["mfe"].to_numpy() >= T
    return np.where(win, T, np.where(df["stopped"].to_numpy(), -1.0, df["endR"].to_numpy())) - BP * df["c1"].to_numpy()


def daystat(df, r):
    """Mean R per trade and t on daily sums (trades of one day are dependent)."""
    if len(df) < 30:
        return None
    g = pd.Series(r).groupby([df["sym"].to_numpy(), df["day"].to_numpy()]).sum()
    n_days = len(g)
    t = g.mean() / (g.std(ddof=1) / np.sqrt(n_days)) if n_days > 2 and g.std() > 0 else 0.0
    return dict(n=len(df), avg=float(np.mean(r)), t=float(t))


def cell(st):
    return "        —" if not st else f"{st['avg']:+.2f} ({st['t']:+.1f})"


FEATS = [
    ("Fibonacci depth", "lv", [(0.5, 0.618), (0.618, 0.705), (0.705, 0.79), (0.79, 0.887)]),
    ("trigger", "kind", ["OB", "RB", "FVG"]),
    ("CE confluence (number of TFs)", "conf", [0, 1, 2, 3]),
    ("1H/4H CE in the zone", "conf_htf", [False, True]),
    ("4H trend with the trade", "tr4h", [False, True]),
    ("1H trend with the trade", "tr1h", [False, True]),
    ("15m trend with the trade", "tr15", [False, True]),
    ("4H discount (below 50% of the range)", "disc4h", [False, True]),
    ("1H discount", "disc1h", [False, True]),
    ("sweep at the wave low", "swept", [False, True]),
    ("wave broke structure (MSS)", "mss", [False, True]),
    ("wave size, ATR", "legA", [(2, 4), (4, 6), (6, 10), (10, 999)]),
    ("stop, ATR", "stopA", [(0, 0.5), (0.5, 1), (1, 2), (2, 999)]),
    ("entry time", "minute", [(570, 600), (600, 630), (630, 660)]),
    ("minutes after the wave high", "age", [(0, 5), (5, 15), (15, 61)]),
]
TGTS = ["1", "2", "3", "leg", "liq"]


def mask(df, col, v):
    if isinstance(v, tuple):
        return (df[col] >= v[0]) & (df[col] < v[1])
    if col == "conf" and v == 3:
        return df[col] >= 3
    return df[col] == v


def table(df, title):
    R = {tg: outcome(df, tg) for tg in TGTS}
    print(f"\n== {title}: {len(df)} entries · mean R per trade (t by day), costs {BP} bp")
    print(f"  {'':<40}{'n':>6}  " + "".join(f"{('target ' + x + 'R') if x.isdigit() else ('wave high' if x == 'leg' else 'liq.≥2R'):>14}" for x in TGTS))
    print(f"  {'ALL ENTRIES':<40}{len(df):>6}  " + "".join(f"{cell(daystat(df, R[tg])):>14}" for tg in TGTS))
    for name, col, vals in FEATS:
        print(f"  {name}")
        for v in vals:
            mk = mask(df, col, v).to_numpy()
            lab = f"{v[0]}–{v[1] if v[1] < 900 else '…'}" if isinstance(v, tuple) else ("≥3" if col == "conf" and v == 3 else str(v))
            sub = df[mk]
            print(f"    {lab:<38}{mk.sum():>6}  " + "".join(f"{cell(daystat(sub, R[tg][mk])):>14}" for tg in TGTS))


def cache_path():
    return ROOT / "data-cache" / "ote22_rows.pkl"


def rows():
    p = cache_path()
    if p.exists():
        return pd.read_pickle(p)
    df = load_all()
    df.to_pickle(p)
    return df


if __name__ == "__main__":
    df = rows()
    disc = df[(df.sym == "NQ") & (df.t < SPLIT)]
    if len(sys.argv) < 2:
        table(disc, "STAGE 1 · search: NQ 2023–2024")
