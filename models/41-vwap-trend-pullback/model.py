"""
41 · Pullback to VWAP +1σ in a trend, on the side of the 4-day value area. NQ and ES, 1m (Dukascopy), 2023–2026.
Run:  python models/41-vwap-trend-pullback/model.py

Context:
    session VWAP from 9:30 NY, ±1σ and ±2σ bands (volume-weighted standard deviation of the typical price);
    4-day composite — profile of the 4 prior regular sessions combined (5-pt bins NQ / 1-pt ES, VA 70%);
    context: open above the 4d VAH → longs only, below the 4d VAL → shorts only, inside → no trades;
    VWAP state: two consecutive 5m closes above +1σ → uptrend (two inside ±1σ → rotation).
Long (short mirrored), entries 9:45–13:00:
    signal   in an uptrend a minute pierces +1σ and closes above it
    stop     signal-minute low − 0.1·ATR(1m), at least 0.02% of price
    target   +2σ, but no closer than 1.5R; time exit at 15:00; one open trade at a time
Stop and target in the same minute = stop.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka  # noqa: E402
from qm.stats import report  # noqa: E402

STEP = {"NQ": 5.0, "ES": 1.0}


def value_area(tp, vv, step):
    b = np.floor(tp / step).astype(np.int64)
    u, inv = np.unique(b, return_inverse=True)
    vol = np.bincount(inv, vv)
    order = np.argsort(-vol)
    va = u[order[: np.searchsorted(np.cumsum(vol[order]) / vol.sum(), .7) + 1]]
    return va.min() * step, (va.max() + 1) * step


def walk(h, l, c, i, d, stop, tgt, end):
    R = (c[i] - stop) * d
    for k in range(i + 1, end + 1):
        if (l[k] <= stop) if d > 0 else (h[k] >= stop):
            return -1.0, k
        if (h[k] >= tgt) if d > 0 else (l[k] <= tgt):
            return (tgt - c[i]) * d / R, k
    return (c[end] - c[i]) * d / R, end


def trades(sym):
    D = duka.load(sym)
    h, l, c, v, mins, atr, t = D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rows, hist = [], []
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            hist = []
            continue
        s = slice(i0, end + 1)
        tp, vv = (h[s] + l[s] + c[s]) / 3, np.maximum(v[s], 1e-9)
        if len(hist) == 4:
            val4, vah4 = value_area(np.concatenate([x[0] for x in hist]), np.concatenate([x[1] for x in hist]), STEP[sym])
            bg = 1 if c[i0] > vah4 else (-1 if c[i0] < val4 else 0)
            cv = np.cumsum(vv)
            vw = np.cumsum(tp * vv) / cv
            sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
            state, busy, endx = 0, -1, min(i0 + 330, end)
            for k in range(i0 + 15, i0 + 211):
                j = k - i0
                if j % 5 == 4:
                    a = j - 5
                    if c[i0 + a] > vw[a] + sd[a] and c[k] > vw[j] + sd[j]:
                        state = 1
                    elif c[i0 + a] < vw[a] - sd[a] and c[k] < vw[j] - sd[j]:
                        state = -1
                    elif abs(c[i0 + a] - vw[a]) <= sd[a] and abs(c[k] - vw[j]) <= sd[j]:
                        state = 0
                if bg == 0 or state != bg or k <= busy or not np.isfinite(atr[k]) or sd[j] <= 0:
                    continue
                d = bg
                band = vw[j] + d * sd[j]
                if not ((l[k] <= band < c[k]) if d > 0 else (h[k] >= band > c[k])):
                    continue
                stop = (l[k] if d > 0 else h[k]) - d * .1 * atr[k]
                R = (c[k] - stop) * d
                if R < 2e-4 * c[k]:
                    continue
                tgt = vw[j] + d * 2 * sd[j]
                tgt = max(tgt, c[k] + 1.5 * R) if d > 0 else min(tgt, c[k] - 1.5 * R)
                r, busy = walk(h, l, c, k, d, stop, tgt, endx)
                rows.append(dict(sym=sym, t=int(t[k]), side=d, risk_bp=R / c[k] * 1e4, r=r))
        hist = (hist + [(tp, vv)])[-4:]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    T = pd.concat([trades(s) for s in ("NQ", "ES")]).sort_values("t")
    report("VWAP ±1σ trend pullback · 4d context · NQ + ES", T)
    report("  NQ", T[T.sym == "NQ"])
    report("  ES", T[T.sym == "ES"])
