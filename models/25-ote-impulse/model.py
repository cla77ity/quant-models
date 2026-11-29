"""
25 · OTE 0.618 from a 5m impulse with PD-array confluence. NQ and ES, 1m (Dukascopy), 2023–2026.
Run:  python models/25-ote-impulse/model.py

Long (short mirrored), NY AM window 9:30–11:00:
    impulse     low O → high X on 5m bars within the last 4 hours, X − O ≥ 2·ATR(5m); pullback started, 0.618 not yet touched
    entry       limit at 0.618 = X − 0.618·(X − O)
    confluence  CE of an untouched FVG / OB / RB on 5m, 15m, 1H or 4H within 0.15·ATR(5m) of the level (≥ 1 required)
    filter      4H structural uptrend (close above the last fractal swing high)
    stop        0.79 − 0.1·ATR(5m)
    exit        break-even at +1.5R, then trail max(since entry) − 2·ATR(5m), target 4R, flat at 15:55
Fills on 1m: stop and target in the same minute = stop; break-even and trailing apply from the next minute;
a stop above the market fills at the previous minute's close.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka, ote  # noqa: E402
from qm.stats import report  # noqa: E402

KZ0, KZ1, LOOK = 570, 660, 48          # 9:30–11:00 NY, impulse within the last 48 5m candles
BE_AT, TRAIL_ATR, TP_R = 1.5, 2.0, 4.0


def exit_path(H, L, C, f, end, e, stop, A):
    """Trade result in R: break-even at +BE_AT R, trailing TRAIL_ATR·ATR from the high, target TP_R."""
    R = e - stop
    tp, hi, be = e + TP_R * R, e, False
    for k in range(f, end + 1):
        if L[k] <= stop:
            fill = min(stop, C[k - 1]) if k > f else stop
            return (fill - e) / R
        if k > f and H[k] >= tp:
            return TP_R
        hi = max(hi, H[k])
        if hi >= e + BE_AT * R:
            be = True
        if be:
            stop = max(stop, e, hi - TRAIL_ATR * A)
    return (C[end] - e) / R


def signals(D, sym, side):
    W = ote.world(D, side)
    P = ote.prepare(W)
    B, A5, Z, dk = P["B5"], P["atr5"], P["Z"], P["dk"]
    h, l, last = B["h"], B["l"], B["last"]
    H1, L1, C1, mins, t = W["h"], W["l"], W["c"], W["min"], W["t"]
    out, seen = [], set()
    for j in range(LOOK + 2, len(B["c"]) - 1):
        if not (KZ0 - 5 <= mins[last[j]] < KZ1 - 1):
            continue
        A = A5[j]
        if not np.isfinite(A) or A <= 0:
            continue
        a = j - LOOK
        iX = a + int(np.argmax(h[a:j + 1]))
        if iX == j or iX <= a:
            continue
        iO = a + int(np.argmin(l[a:iX + 1]))
        X, O = h[iX], l[iO]
        s = X - O
        if iO == iX or s < 2 * A or (iO, iX) in seen:
            continue
        e = X - 0.618 * s
        if l[iX + 1:j + 1].min() <= e:
            continue
        mm = np.arange(last[j] + 1, last[j + 1] + 1)
        mm = mm[(mins[mm] >= KZ0) & (mins[mm] < KZ1)]
        nh = np.flatnonzero(H1[mm] > X)
        if len(nh):
            mm = mm[:nh[0]]
        hit = np.flatnonzero(L1[mm] < e)
        if not len(mm) or not len(hit):
            continue
        now = last[j]
        zones = ote.active(Z, now, t[now], e - 0.15 * A, e + 0.15 * A)
        if not zones:
            continue
        seen.add((iO, iX))
        f = int(mm[hit[0]])
        stop = X - 0.79 * s - 0.1 * A
        end = f
        while end < len(C1) - 1 and not (955 <= mins[end] < 1200):
            end += 1
        out.append(dict(sym=sym, side=side, t=int(t[f]), day=int(dk[f]), conf=len({z[1] for z in zones}),
                        trend4h=bool(ote.trend_up(P["T4h"], f)), r=exit_path(H1, L1, C1, f, end, e, stop, A),
                        r_2R=exit_path_fixed(H1, L1, C1, f, end, e, stop), risk_bp=(e - stop) / abs(e) * 1e4))
    return out


def exit_path_fixed(H, L, C, f, end, e, stop, T=2.0):
    """Control: a single 2R target without trade management."""
    R = e - stop
    for k in range(f, end + 1):
        if L[k] <= stop:
            return -1.0
        if k > f and H[k] >= e + T * R:
            return T
    return (C[end] - e) / R


def trades():
    p = ROOT / "data-cache" / ("m25_public.pkl" if duka.SOURCE == "duka" else f"m25_public_{duka.SOURCE}.pkl")
    if p.exists():
        return pd.read_pickle(p)
    rows = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            rows += signals(D, sym, side)
    T = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
    T.to_pickle(p)
    return T


if __name__ == "__main__":
    T = trades()
    base = T[T.trend4h]
    report("OTE 0.618 · 4H trend · BE 1.5R + 2·ATR trail + 4R target (main)", base)
    report("  by instrument: NQ", base[base.sym == "NQ"])
    report("  by instrument: ES", base[base.sym == "ES"])
    report("  ≥ 2 confluences", base[base.conf >= 2])
    report("Control: 2R target without management", base.assign(r=base.r_2R))
    report("Control: no 4H filter", T)
