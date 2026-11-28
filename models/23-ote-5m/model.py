"""
23 · OTE + entry trigger entirely on 5m, 4H / 1H bias.   Run:  python models/23-ote-5m/model.py

The same study as model 22, but with the structure on 5m:
    • wave = lowest low O → highest high X of 5m candles over the last 4 hours (48 candles), X − O ≥ 2 ATR(5m);
    • pullback level f = (X − price)/(X − O): 0.5 — midpoint, OTE 0.618–0.79, trigger proximal edge in 0.5…0.886;
    • 5m triggers anywhere in the wave: OB (bearish candle), RB (lower wick ≥ 50%), FVG; limit at the proximal edge,
      stop beyond the distal edge;
    • the limit is placed at a 5m close and lives through the next 5m candle (its minutes, NY AM 9:30–11:00);
      if the wave high is exceeded earlier in that candle — no fill; fills and the whole trade path are on 1m;
    • confluence — CE of untouched 15m / 1H / 4H PD arrays inside the trigger zone (±25% of its width).
Rule search on NQ 2023–2024 only; validation on NQ 2025–2026 and ES (both halves).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m22_for_23", ROOT / "models/22-ote-factors/model.py")
m22 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m22)
m21, m20, m19 = m22.m21, m22.m20, m22.m19
KZ0, KZ1 = 570, 660
LOOK = 48


def collect(W, sym):
    P = m21.prepare(W)
    P20 = P["P20"]
    P19 = P20["P19"]
    B = P19["B5"]
    o, h, l, c, last = B["o"], B["h"], B["l"], B["c"], B["last"]
    A5 = P19["atr5"]
    ph = P20["E"]["5m"]["ph"]
    H1, L1, C1, mins, t = W["h"], W["l"], W["c"], W["min"], W["t"]
    dk = P19["dk"]
    N, NB = len(C1), len(c)
    out = []
    seen = set()
    for j in range(LOOK + 2, NB - 1):
        m_close = mins[last[j]]
        if not (KZ0 - 5 <= m_close < KZ1 - 1):
            continue
        A = A5[j]
        if not np.isfinite(A) or A <= 0:
            continue
        a = j - LOOK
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
        # minutes of the next 5m candle, inside the kill zone only; until the wave high is first exceeded
        f0, f1 = last[j] + 1, last[j + 1] + 1
        mm = np.arange(f0, f1)
        mm = mm[(mins[mm] >= KZ0) & (mins[mm] < KZ1)]
        if not len(mm):
            continue
        newhi = np.flatnonzero(H1[mm] > X)
        if len(newhi):
            mm = mm[:newhi[0]]
        if not len(mm):
            continue
        k = np.arange(iO, iX + 1)
        bl = np.minimum(o[k], c[k])
        rg = h[k] - l[k]
        rbm = (rg > 0) & (bl - l[k] >= 0.5 * rg)
        trig = [("OB", kk, h[kk], l[kk]) for kk in k[c[k] < o[k]]]
        trig += [("RB", kk, b_, l[kk]) for kk, b_ in zip(k[rbm], bl[rbm])]
        trig += [("FVG", kk, l[kk], h[kk - 2]) for kk in k[2:] if l[kk] > h[kk - 2] and kk - 2 >= iO]
        d = dk[last[j]]
        for kind, kk, prox, far in trig:
            lv = (X - prox) / s
            key = (sym, W["side"], kind, kk)
            if not (0.5 <= lv <= 0.886) or prox >= pb or far >= prox or key in seen:
                continue
            R = prox - far
            if R < 1e-4 * abs(prox):
                continue
            hit = np.flatnonzero(L1[mm] < prox)
            if not len(hit):
                continue
            f = int(mm[hit[0]])
            seen.add(key)
            now = last[j]
            w = 0.25 * R
            tfs = {z[1] for z in m19.active(P19, now, t[now], far - w, prox + w) if z[1] != "5m"}
            r_ = np.searchsorted(ph, iO) - 1
            while r_ >= 0 and ph[r_] + 2 > iO:
                r_ -= 1
            mss = bool(r_ >= 0 and ph[r_] >= iO - 48 and X > h[ph[r_]])
            disc = {}
            for tf in ("1h", "4h"):
                Hd = P20["H"][tf]
                kb = Hd["B"]["closed"][f]
                lo_, hi_ = Hd["eq_lo"][kb], Hd["eq_hi"][kb]
                disc[tf] = bool(np.isfinite(lo_) and prox < (lo_ + hi_) / 2)
            a1 = last[iO - 1] + 1
            iO_min = a1 + int(np.argmin(L1[a1:last[iO] + 1]))
            tg = m21.targets(W, P, f, prox, X, d)
            mfe, stopped, endR, q = 0.0, False, None, f
            while q < N:
                if L1[q] <= far:
                    stopped = True; break
                if q > f:
                    mfe = max(mfe, (H1[q] - prox) / R)
                    if 955 <= mins[q] < 1200:
                        endR = (C1[q] - prox) / R; break
                q += 1
            tr1h, tr4h = m21.trend_at(P20["H"]["1h"], f), m21.trend_at(P20["H"]["4h"], f)
            out.append(dict(sym=sym, side=W["side"], t=int(t[f]), day=d, kind=kind, lv=lv, R=R, stopA=R / A, legA=s / A,
                            age=j - iX, minute=int(mins[f]), conf=len(tfs), conf_htf=bool(tfs & {"1h", "4h"}),
                            tr15=m21.trend_at(P["H15"], f), tr1h=tr1h, tr4h=tr4h, trboth=tr1h and tr4h,
                            disc1h=disc["1h"], disc4h=disc["4h"], swept=m21.swept_at(W, P, iO_min, O, d) is not None, mss=mss,
                            c1=1e-4 * abs(prox) / R, mfe=mfe, stopped=stopped,
                            endR=endR if endR is not None else (C1[min(q, N - 1)] - prox) / R,
                            XR=(X - prox) / R, liqR=((tg[0] - prox) / R) if tg else np.nan))
    return out


def rows():
    p = ROOT / "data-cache" / "ote23_rows.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    rs = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            rs += collect(m19.world(D, side), sym)
            print(f"  {sym} {'long' if side > 0 else 'short'}: {len(rs)} entries total", flush=True)
    df = pd.DataFrame(rs)
    df.to_pickle(p)
    return df


m22.FEATS = m22.FEATS[:7] + [("1H AND 4H trend together", "trboth", [False, True])] + m22.FEATS[7:]
m22.FEATS = [(n, c, ([(0, 6), (6, 18), (18, 49)] if c == "age" else v)) for n, c, v in m22.FEATS]
m22.FEATS = [(("5m candles after the wave high" if c == "age" else n), c, v) for n, c, v in m22.FEATS]

RULES = {
    "B1 4H trend": lambda d: d.tr4h,
    "B2 1H trend": lambda d: d.tr1h,
    "B3 1H and 4H trend": lambda d: d.trboth,
}

if __name__ == "__main__":
    df = rows()
    SPLIT = m22.SPLIT
    disc = df[(df.sym == "NQ") & (df.t < SPLIT)]
    m22.table(disc, "STAGE 1 · search (5m): NQ 2023–2024")
