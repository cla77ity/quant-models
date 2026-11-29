"""
43 · 1m scalp: 0.618 pullback of the last impulse that coincides with session VWAP or its ±1σ band.
NQ and ES, 1m CME futures (Databento; QM_DATA=duka for Dukascopy), 2023–2026. Rules were fixed before the first run.
Run:  python models/43-scalp-618-vwap/model.py

Sizes are given in NQ points at NQ = 25 000 and converted to basis points of price (1 pt = 0.4 bp),
so the filters mean the same move in 2023 and in 2026. ES uses the same bp × 0.62 (median 1m range of ES ≈ 0.62 of NQ in 2023–24).

Long (short mirrored), touch minutes 9:32–10:59 NY:
    VWAP      session VWAP from 9:30 on the typical price, ±1σ (volume-weighted); at the touch minute i only
              minutes up to i−1 are used
    impulse   H = highest high of the last 30 closed minutes, L = lowest low of the 30 minutes before H,
              H − L ≥ 25 pt (10 bp); the wave lives inside one day (from 8:00 NY)
    touch     minute i is the first after H with low ≤ F = H − 0.618·(H − L)
    confluence |F − level| ≤ 2.5 pt (1 bp), level = VWAP, +1σ or −1σ
    trend     close[i−1] > VWAP[i−1], VWAP rising (VWAP[i−1] > VWAP[i−6]), 4H structure trend up (closed 4H bars)
    entry     market at the close of minute i+1 if it closes above F; one attempt per wave
    stop      min(low[i], low[i+1]) − 2 ticks; widened to 5 pt if closer, trade skipped if wider than 15 pt
    target    nearest of {VWAP, H} above the entry, clipped to 1.5R…2R
    time exit close of the 15th minute after entry
    limits    one open trade per instrument, ≤ 6 trades a day, stop for the day after −3R (before costs)
Stop and target in the same minute = stop; a gap through the stop fills at the open.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka, ote  # noqa: E402
from qm.stats import COSTS, fmt, report, stats  # noqa: E402

# All sizes in bp of price (at NQ = 25 000: 1 point = 0.4 bp)
PT = 0.4                       # 1 NQ point in bp
P = dict(imp=25 * PT, tol=2.5 * PT, smin=5 * PT, smax=15 * PT)
SCALE = {"NQ": 1.0, "ES": 0.62}  # ES moves less than NQ in percent, so thresholds are smaller
TICK = 0.25                    # NQ and ES tick in points
FIB, LOOK, HOLD = 0.618, 30, 15
T0, T1 = 572, 660              # touch minutes: 9:32 … 10:59 NY
CACHE = ROOT / "data-cache"


def session_vwap(h, l, c, v):
    """Cumulative VWAP and σ: value [k] includes minutes 0..k (known at the close of minute k)."""
    tp = (h + l + c) / 3
    w = np.maximum(v, 1e-9)                  # Dukascopy volume is synthetic; avoid zeros
    cw = np.cumsum(w)
    vw = np.cumsum(tp * w) / cw
    sd = np.sqrt(np.maximum(np.cumsum(tp * tp * w) / cw - vw * vw, 0))
    return vw, sd


def walk(W, e, stop, tgt, last):
    """Walk the trade from minute e+1 to last. The stop is checked first (stop and target in one bar = stop)."""
    o, h, l, c = W["o"], W["h"], W["l"], W["c"]
    entry, R = c[e], c[e] - stop
    for k in range(e + 1, last + 1):
        if l[k] <= stop:
            return (min(o[k], stop) - entry) / R, k    # gap through the stop fills at the open
        if h[k] >= tgt:
            return (tgt - entry) / R, k
    return (c[last] - entry) / R, last                  # time exit


def candidates(W, sym, conf=True, trend=True, days=None):
    """All signals in the long-side world W (prices mirrored for shorts). Returns a list of candidate dicts."""
    o, h, l, c, v, mins, dates, t = W["o"], W["h"], W["l"], W["c"], W["v"], W["min"], W["date"], W["t"]
    k4 = ote.structure_trend(W, 240) if trend else None    # 4H trend from closed 4H bars only
    sc = SCALE[sym]
    out = []
    # day boundaries: indices where the date changes
    cut = np.flatnonzero(dates[1:] != dates[:-1]) + 1
    starts, ends = np.r_[0, cut], np.r_[cut, len(c)]
    for s, e_ in zip(starts, ends):
        if days is not None and dates[s] not in days:
            continue
        m = mins[s:e_]
        i0 = np.flatnonzero(m == 570)                       # 9:30 minute: VWAP start
        if not len(i0):
            continue
        i0 = s + i0[0]
        s0 = s + np.searchsorted(m, 480)                    # waves are searched from 8:00
        stop_at = s + np.searchsorted(m, T1 + HOLD + 2)     # nothing after 11:17 is needed
        stop_at = min(stop_at, e_)
        vw, sd = session_vwap(h[i0:stop_at], l[i0:stop_at], c[i0:stop_at], v[i0:stop_at])
        used = set()
        for i in range(i0 + 2, stop_at - 1):
            if not (T0 <= mins[i] < T1):
                continue
            px = abs(c[i - 1])
            bp = px / 1e4 * sc                              # 1 threshold bp in this instrument's points
            # --- impulse: closed minutes up to i−1 only ---
            a = max(s0, i - LOOK)
            seg = h[a:i]
            jH = a + len(seg) - 1 - int(np.argmax(seg[::-1]))   # last high
            b = max(s0, jH - LOOK)
            if jH - b < 1:
                continue
            jL = b + int(np.argmin(l[b:jH]))
            H, L = h[jH], l[jL]
            if H - L < P["imp"] * bp:
                continue
            F = H - FIB * (H - L)
            # first touch after H: no minute before i reached F
            if jH + 1 < i and l[jH + 1:i].min() <= F:
                continue
            if l[i] > F or (jL, jH) in used:
                continue
            used.add((jL, jH))                              # one attempt per wave
            q = i - 1 - i0                                  # VWAP from closed minutes up to i−1
            if trend:
                if not (c[i - 1] > vw[q] and vw[q] > vw[max(0, q - 5)] and q >= 1):
                    continue
                if not ote.trend_up(k4, i):
                    continue
            if conf and min(abs(F - vw[q]), abs(F - vw[q] - sd[q]), abs(F - vw[q] + sd[q])) > P["tol"] * bp:
                continue
            # --- confirmation: the next minute closes above 0.618 ---
            j = i + 1
            if c[j] <= F:
                continue
            entry = c[j]
            stop = min(l[i], l[j]) - 2 * TICK
            R = entry - stop
            if R < P["smin"] * bp:                          # stop too close: widen to 5 pt
                stop, R = entry - P["smin"] * bp, P["smin"] * bp
            if R > P["smax"] * bp:                          # stop too wide: skip the trade
                continue
            lv = [x for x in (vw[j - i0], H) if x > entry]  # VWAP at the close of j is already known
            tgt = min(lv) if lv else entry + 2 * R
            tgt = min(max(tgt, entry + 1.5 * R), entry + 2 * R)
            last = min(j + HOLD, len(c) - 1)
            r, x = walk(W, j, stop, tgt, last)
            out.append(dict(e=j, x=x, r=r, R=R, mult=(tgt - entry) / R, stop=stop, tgt=tgt, entry=entry,
                            F=F, H=H, L=L, t=int(t[j]), date=dates[j]))
    return out


def select(C, max_day=6, stop_day=-3.0):
    """One trade at a time, ≤ 6 a day, stop for the day after −3R."""
    C = sorted(C, key=lambda z: z["e"])
    rows, busy, day, n, pnl = [], -1, None, 0, 0.0
    for z in C:
        if z["date"] != day:
            day, n, pnl = z["date"], 0, 0.0
        if z["e"] <= busy or n >= max_day or pnl <= stop_day:
            continue
        rows.append(z)
        busy, n, pnl = z["x"], n + 1, pnl + z["r"]
    return rows


def trades(sym, conf=True, trend=True, flip=False):
    """Trades for one instrument. flip=True also stores the opposite-direction result of each trade (control)."""
    D = duka.load(sym)
    Ws = {1: ote.world(D, 1), -1: ote.world(D, -1)}
    C = []
    for side, W in Ws.items():
        for z in candidates(W, sym, conf, trend):
            z["side"] = side
            C.append(z)
    rows = select(C)
    for z in rows:
        z["sym"] = sym
        z["risk_bp"] = z["R"] / abs(z["entry"]) * 1e4
        z["risk_pts"] = z["R"]
        if flip:  # same entry, same stop and target distance, opposite direction
            W = Ws[-z["side"]]
            e, en = z["e"], W["c"][z["e"]]
            z["r_flip"], _ = walk(W, e, en - z["R"], en + z["mult"] * z["R"], min(e + HOLD, len(W["c"]) - 1))
    return pd.DataFrame(rows)


def lookahead_check(sym, n=25, seed=7):
    """Cut the data at the entry minute and re-derive signals: entry, stop and target must match.
    If VWAP, swings or the 4H trend looked ahead, the cut would change them."""
    D = duka.load(sym)
    rng = np.random.default_rng(seed)
    bad = checked = 0
    for side in (1, -1):
        W = ote.world(D, side)
        full = candidates(W, sym)
        for z in rng.choice(full, size=min(n, len(full)), replace=False):
            cut = z["e"] + 1                                # data ends at the close of the entry minute
            Wc = {k: (v[:cut] if isinstance(v, np.ndarray) and len(v) == len(D["t"]) else v) for k, v in W.items()}
            got = [y for y in candidates(Wc, sym, days={z["date"]}) if y["e"] == z["e"]]
            ok = len(got) == 1 and all(np.isclose(got[0][k], z[k]) for k in ("entry", "stop", "tgt", "F"))
            bad += not ok
            checked += 1
    return checked, bad


def line(name, T, cost, a="2025-01-01", b=None):
    print(f"  {name:<28} {fmt(stats(T, cost, a, b))}")


def no_top(T, k=5, a="2025-01-01"):
    q = T[T.t >= pd.Timestamp(a, tz="UTC").value // 10**6]
    return q.drop(q.r.nlargest(k).index)


def fresh(p):
    """The cache is valid only if newer than the 1m data files (otherwise the data changed: recompute)."""
    src = [CACHE / f"DK_{s}_1m.npz" for s in ("NQ", "ES")]
    return p.exists() and all(not f.exists() or p.stat().st_mtime > f.stat().st_mtime for f in src)


if __name__ == "__main__":
    pk = CACHE / "m43_trades.pkl"
    if fresh(pk):
        T = pd.read_pickle(pk)
    else:
        T = pd.concat([trades(s, flip=True) for s in ("NQ", "ES")], ignore_index=True).sort_values("t")
        T.to_pickle(pk)
    T = T.reset_index(drop=True)

    print("\n== 43 · 0.618 + VWAP scalp · NQ + ES · 2025–26")
    for cn, bp in (("before costs", 0.0), ("CME", COSTS["CME"]), ("CFD", COSTS["CFD"])):
        line(cn, T, bp)
    print("  2023–24:")
    for cn, bp in (("before costs", 0.0), ("CME", COSTS["CME"]), ("CFD", COSTS["CFD"])):
        line(cn, T, bp, "2023-01-01", "2025-01-01")
    q = T[T.t >= pd.Timestamp("2025-01-01", tz="UTC").value // 10**6]
    print(f"  median stop: {q.risk_bp.median():.1f} bp  (NQ {q[q.sym == 'NQ'].risk_pts.median():.1f} pt, "
          f"ES {q[q.sym == 'ES'].risk_pts.median():.2f} pt) → 1 bp = {1 / q.risk_bp.median():.2f}R; "
          f"CME {COSTS['CME'] / q.risk_bp.median():.2f}R, CFD {COSTS['CFD'] / q.risk_bp.median():.2f}R per trade")
    print(f"  exits: target {np.mean(q.r >= q.mult - 1e-9):.0%}, stop {np.mean(q.r <= -1 + 1e-9):.0%}, time {np.mean((q.r > -1 + 1e-9) & (q.r < q.mult - 1e-9)):.0%}"
          f"  · mean target {q.mult.mean():.2f}R")

    print("\n-- slippage on top of CME (2025–26)")
    for tk in (1, 2):
        S = T.copy()
        S["r"] = S.r - tk * TICK / S.risk_pts            # +tk ticks round trip, in R
        line(f"CME + {tk} tick round trip", S, COSTS["CME"])
        line(f"CFD + {tk} tick round trip", S, COSTS["CFD"])

    print("\n-- per instrument / year (CME)")
    for s in ("NQ", "ES"):
        line(s, T[T.sym == s], COSTS["CME"])
    yr = pd.to_datetime(T.t, unit="ms").dt.year
    for y in (2023, 2024, 2025, 2026):
        line(str(y), T[yr == y], COSTS["CME"], "2000-01-01")
    line("without top-5 trades", no_top(T), COSTS["CME"], "2000-01-01")
    line("before costs, w/o top-5", no_top(T), 0.0, "2000-01-01")

    print("\n-- controls (2025–26)")
    rr = np.random.default_rng(2024)
    evs = []
    for _ in range(500):
        f = rr.random(len(q)) < .5
        evs.append(np.where(f, q.r_flip, q.r).mean())
    print(f"  random direction, before costs: EV {np.mean(evs):+.3f}R (95% {np.percentile(evs, 2.5):+.3f}…{np.percentile(evs, 97.5):+.3f}) "
          f"vs model {q.r.mean():+.3f}R; always opposite {q.r_flip.mean():+.3f}R")
    for nm, kw in (("no VWAP confluence", dict(conf=False)), ("no trend filters", dict(trend=False)),
                   ("no confluence, no trend", dict(conf=False, trend=False))):
        pc = CACHE / f"m43_{nm.replace(' ', '_').replace(',', '')}.pkl"
        if fresh(pc):
            X = pd.read_pickle(pc)
        else:
            X = pd.concat([trades(s, **kw) for s in ("NQ", "ES")], ignore_index=True).sort_values("t")
            X.to_pickle(pc)
        line(nm + " · before", X, 0.0)
        line(nm + " · CME", X, COSTS["CME"])

    print("\n-- look-ahead check (cut data at the entry minute, recompute signals)")
    for s in ("NQ", "ES"):
        n, bad = lookahead_check(s)
        print(f"  {s}: {n} signals re-derived, {bad} mismatches")
