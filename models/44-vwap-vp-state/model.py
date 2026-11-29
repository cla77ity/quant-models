"""
44 · VWAP + volume profile scalping with the VWAP state switch ("How I Scalp With VWAP + Volume Profile", Orochi Trading).
NQ and ES, 1m CME futures (Databento; QM_DATA=duka for Dukascopy), signals on 2m bars, 2017–2026. Rules fixed before the first run.
Run:  python models/44-vwap-vp-state/model.py

Tools (as in the video's settings):
    VWAP      session anchor 9:30 NY, HLC3, standard-deviation bands 1 / 1.5 / 2
    profile   prior balance = yesterday's regular session 9:30–16:00, value area 68%, POC (TradingView expansion from the POC)
    state     VWAP slope = (VWAP now − VWAP 30 min ago) / σ: flat if |slope| < 0.3 (rotation), sloped otherwise (imbalance)
    rule 1    VWAP is trusted only after the first hour: entries 10:30–15:30 NY, flat at 15:59
    rule 2    trade the edges (±1σ, ±1.5σ, VAH / VAL), never the POC or the VWAP mean
Setups (2m bar closes; short mirrored):
    E1 confluence fade     flat VWAP; yesterday's VAL within 0.25σ of VWAP −1σ (both tools agree); a 2m bar pierces the zone and
                           closes back above it → long; TP1 VWAP (50%, stop to break-even), TP2 +1σ (full traversal)
    E2 confluence breakout two 2m closes below the confluence zone (acceptance), then within 30 min a retest of the VAL from below
                           that closes back below → short; target 2R
    E3 flat extreme fade   flat VWAP; a bar pierces −1.5σ and closes back above it → long; TP1 VWAP (50%, BE), TP2 +1σ
    E4 sloped pullback     slope ≥ 0.3; previous close above +1σ; a bar dips to +1σ and closes above it → long;
                           exit when the VWAP flattens (slope < 0.15 at a 2m close) — "stop holding for more"
    E5 failed auction      flat VWAP; one 2m close below yesterday's VAL, the next closes back inside → long; TP1 POC (50%, BE), TP2 VAH
    E6 re-acceptance       ≥ 30 min of closes below the VAL, then two closes inside and the VWAP sloped up → long; TP1 POC, TP2 VAH
Stop beyond the signal bar extreme (E5/E6: the last 6 minutes) − 0.1·ATR(1m), at least 0.02% of price. Fills on 1m after entry:
stop and target in the same minute = stop. One open trade per setup and instrument. Order-flow confirmation from the video is not coded.
Controls: E1/E3/E5 without the VWAP state filter; by instrument and year.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka  # noqa: E402
from qm.stats import COSTS, fmt, stats  # noqa: E402

BIN = {"NQ": 1.0, "ES": 0.25}
VA = 0.68
FLAT, FLAT_EXIT, CONF = 0.3, 0.15, 0.25


def profile(h, l, v, bin_):
    """Yesterday's regular-session profile: POC, VAH, VAL (value area grows from the POC toward the larger neighbour)."""
    k0 = int(np.floor(l.min() / bin_)); nb = int(np.floor(h.max() / bin_)) - k0 + 1
    vol = np.zeros(nb)
    for a, b, x in zip(np.floor(l / bin_).astype(int) - k0, np.floor(h / bin_).astype(int) - k0, v):
        vol[a:b + 1] += x / (b - a + 1)
    pi = int(np.argmax(vol)); lo = hi = pi; acc = vol[pi]; tot = vol.sum()
    while acc < VA * tot and (lo > 0 or hi < nb - 1):
        up = vol[hi + 1] if hi < nb - 1 else -1; dn = vol[lo - 1] if lo > 0 else -1
        if up >= dn:
            hi += 1; acc += vol[hi]
        else:
            lo -= 1; acc += vol[lo]
    return dict(poc=(k0 + pi + .5) * bin_, vah=(k0 + hi + 1) * bin_, val=(k0 + lo) * bin_)


def walk(h, l, c, i, d, e, stop, exits, end, flat_exit=None):
    """Entry at the close of minute i. exits: [(price, share)...]; after the first partial target the stop goes to break-even.
    flat_exit(k) → True closes the rest at the close of minute k. Returns (R before costs, exit minute)."""
    R = (e - stop) * d
    left, res, kx, st = 1.0, 0.0, 0, stop
    for k in range(i + 1, end + 1):
        if (l[k] <= st) if d > 0 else (h[k] >= st):
            return res + left * (st - e) * d / R, k
        while kx < len(exits) and ((h[k] >= exits[kx][0]) if d > 0 else (l[k] <= exits[kx][0])):
            part = left if kx == len(exits) - 1 else min(left, exits[kx][1])
            res += part * (exits[kx][0] - e) * d / R; left -= part; kx += 1
            if len(exits) > 1:
                st = e
            if left <= 1e-9:
                return res, k
        if flat_exit is not None and flat_exit(k):
            return res + left * (c[k] - e) * d / R, k
    return res + left * (c[end] - e) * d / R, end


def run(sym):
    D = duka.load(sym)
    o, h, l, c, v, mins, atr, t = D["o"], D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rows, prev = [], None
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            prev = None; continue
        s = slice(i0, end + 1)
        tp = (h[s] + l[s] + c[s]) / 3; vv = np.maximum(v[s], 1e-9)
        cv = np.cumsum(vv); vw = np.cumsum(tp * vv) / cv
        sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
        today = profile(h[s], l[s], v[s], BIN[sym])
        if prev is None:
            prev = today; continue
        VAH, VAL, POC = prev["vah"], prev["val"], prev["poc"]
        slope = lambda j: (vw[j] - vw[j - 30]) / max(sd[j], 1e-9)  # noqa: E731
        busy, acc, outside = {}, {1: None, -1: None}, {1: 0, -1: 0}
        bars = list(range(i0 + 1, end + 1, 2))                       # 2m bar closes: minutes 9:31, 9:33, …
        for n, k in enumerate(bars):
            j = k - i0
            for d in (1, -1):                                          # acceptance is good for 30 minutes
                if acc[d] is not None and n - acc[d] > 15:
                    acc[d] = None; acc.pop(f"c{d}", None)
            bh, bl, bc = max(h[k - 1], h[k]), min(l[k - 1], l[k]), c[k]
            pc = c[k - 2] if n else c[i0]
            # state of prior value for E2 / E5 / E6 (counted from the open, entries only from 10:30)
            above, below = bc > VAH, bc < VAL
            if n >= 1:
                for d, out in ((1, below), (-1, above)):
                    outside[d] = outside[d] + 1 if out else 0
            if not (59 <= j <= 359):
                if n >= 1:
                    for d, z in ((-1, VAL), (1, VAH)):   # acceptance can start before 10:30
                        if (d < 0 and bc < z and pc < z) or (d > 0 and bc > z and pc > z):
                            acc[d] = n
                continue
            A = atr[k]
            if not np.isfinite(A) or A <= 0:
                continue
            sl = slope(j); flat = abs(sl) < FLAT
            m1, sg = vw[j], sd[j]

            def add(name, d, stop, exits=None, rr=None, flat_exit=False):
                if busy.get(name, -1) >= k:
                    return
                e = c[k]; stop = e - d * max((e - stop) * d, 2e-4 * e); R = (e - stop) * d
                if rr is not None:
                    exits = [(e + d * rr * R, 1)]
                if exits[0][0] * d <= e * d:
                    return
                fx = None
                if flat_exit:
                    fx = lambda q: (q - i0) % 2 == 1 and (vw[q - i0] - vw[q - i0 - 30]) * d / max(sd[q - i0], 1e-9) < FLAT_EXIT  # noqa: E731
                r, kx = walk(h, l, c, k, d, e, stop, exits, end, fx)
                busy[name] = kx
                rows.append(dict(sym=sym, t=int(t[k]), strat=name, side=d, r=r, risk_bp=R / e * 1e4, flat=flat))

            # E1 / E2: confluence of yesterday's edge with ±1σ
            for d, edge, band in ((1, VAL, m1 - sg), (-1, VAH, m1 + sg)):
                if sg > 0 and abs(edge - band) <= CONF * sg:
                    zlo, zhi = min(edge, band), max(edge, band)
                    if d > 0 and bl <= zlo and bc > zhi:
                        add("E1" if flat else "E1x", 1, bl - .1 * A, [(m1, .5), (m1 + sg, 1)])
                    if d < 0 and bh >= zhi and bc < zlo:
                        add("E1" if flat else "E1x", -1, bh + .1 * A, [(m1, .5), (m1 - sg, 1)])
                    if d > 0 and bc < zlo and pc < zlo and acc[-1] is None:
                        acc[-1] = n; acc["c-1"] = True
                    if d < 0 and bc > zhi and pc > zhi and acc[1] is None:
                        acc[1] = n; acc["c1"] = True
            for d, z in ((-1, VAL), (1, VAH)):
                if acc[d] is not None and acc.get(f"c{d}") and 0 < n - acc[d] <= 15:
                    if d < 0 and bh >= z - .1 * A and bc < z:
                        add("E2", -1, bh + .1 * A, rr=2)
                    if d > 0 and bl <= z + .1 * A and bc > z:
                        add("E2", 1, bl - .1 * A, rr=2)
            # E3: ±1.5σ extremes
            if sg > 0:
                if bl <= m1 - 1.5 * sg < bc:
                    add("E3" if flat else "E3x", 1, bl - .1 * A, [(m1, .5), (m1 + sg, 1)])
                if bh >= m1 + 1.5 * sg > bc:
                    add("E3" if flat else "E3x", -1, bh + .1 * A, [(m1, .5), (m1 - sg, 1)])
            # E4: pullback to ±1σ in a sloped VWAP, exit when it flattens
            if sl >= FLAT and pc > vw[j - 2] + sd[j - 2] and bl <= m1 + sg < bc:
                add("E4", 1, bl - .1 * A, [(bc + 50 * (bc - bl + A), 1)], flat_exit=True)
            if sl <= -FLAT and pc < vw[j - 2] - sd[j - 2] and bh >= m1 - sg > bc:
                add("E4", -1, bh + .1 * A, [(bc - 50 * (bh - bc + A), 1)], flat_exit=True)
            # E5: failed auction at yesterday's edge (one close outside, the next back inside)
            p2 = c[k - 4] if n >= 2 else c[i0]
            if pc < VAL <= p2 and VAL < bc < POC:
                add("E5" if flat else "E5x", 1, l[k - 5:k + 1].min() - .1 * A, [(POC, .5), (VAH, 1)])
            if pc > VAH >= p2 and POC < bc < VAH:
                add("E5" if flat else "E5x", -1, h[k - 5:k + 1].max() + .1 * A, [(POC, .5), (VAL, 1)])
            # E6: re-acceptance after ≥ 30 min outside, VWAP sloped toward value
            if outside[1] == 0 and n >= 17 and all(c[k - 2 * q] < VAL for q in range(2, 17)) and VAL < pc < VAH and VAL < bc < POC and sl >= FLAT:
                add("E6", 1, l[k - 5:k + 1].min() - .1 * A, [(POC, .5), (VAH, 1)])
            if outside[-1] == 0 and n >= 17 and all(c[k - 2 * q] > VAH for q in range(2, 17)) and VAL < pc < VAH and POC < bc < VAH and sl <= -FLAT:
                add("E6", -1, h[k - 5:k + 1].max() + .1 * A, [(POC, .5), (VAL, 1)])
        prev = today
    return pd.DataFrame(rows)


NAMES = {"E1": "confluence fade (VA edge = ±1σ, flat VWAP)", "E2": "confluence breakout + retest, 2R",
         "E3": "flat VWAP: ±1.5σ fade", "E4": "sloped VWAP: pullback to ±1σ, exit when VWAP flattens",
         "E5": "failed auction at yesterday's VA (flat VWAP)", "E6": "re-acceptance into yesterday's VA (VWAP sloped toward value)"}
CTRL = {"E1x": "E1 when VWAP is NOT flat (state filter control)", "E3x": "E3 when VWAP is NOT flat", "E5x": "E5 when VWAP is NOT flat"}


def line(name, q, a="2025-01-01", b=None):
    print(f"  {name:<24} CME {fmt(stats(q, COSTS['CME'], a, b))}")


if __name__ == "__main__":
    p = ROOT / "data-cache" / f"m44_trades_{duka.SOURCE}.pkl"
    if p.exists():
        T = pd.read_pickle(p)
    else:
        T = pd.concat([run(s) for s in ("NQ", "ES")], ignore_index=True).sort_values("t"); T.to_pickle(p)
    yr = pd.to_datetime(T.t, unit="ms").dt.year
    for k, nm in {**NAMES, **CTRL}.items():
        q = T[T.strat == k]
        print(f"\n== {k} · {nm}")
        if q.empty:
            print("  no trades"); continue
        print(f"  median stop {q.risk_bp.median():.1f} bp")
        for cn, bp in (("before costs", 0.0), ("CME", COSTS["CME"]), ("CFD", COSTS["CFD"])):
            print(f"  2025–26 {cn:<13} {fmt(stats(q, bp, '2025-01-01'))}")
        line("2017–24", q, "2017-01-01", "2025-01-01")
        line("2017–26", q, "2017-01-01")
        for s in ("NQ", "ES"):
            line(f"{s} 2025–26", q[q.sym == s])
        print("  by year (CME):", " ".join(f"{y} {stats(q[yr == y], COSTS['CME'], '2000-01-01').get('ev', float('nan')):+.2f}" for y in range(2017, 2027)))
