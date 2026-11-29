"""
39 · No ICT: VWAP, volume profile and delta only. NQ and ES, 1m Dukascopy, 2023–2026, entries 9:35–11:00 NY.
Run:  python models/39-vwap-profile/model.py

Tools:
    session VWAP and ±σ bands (from 9:30, on 1m volume);
    profile of yesterday's regular session 9:30–16:00: POC, VAH, VAL (70% of volume);
    delta — a PROXY: Dukascopy has no trade sides, so minute delta is estimated from the close location in the range
    (volume × (2·(c − l)/(h − l) − 1)). A crude footprint substitute: if an idea works, verify it on real
    CME trades.
Strategies (long; short mirrored), rules fixed in advance:
    S1 VWAP reversion — a minute closed below VWAP −2σ, the next came back inside → entry, stop beyond the excursion
       extreme −0.1 ATR, target VWAP (≥ 1R);
    S2 VA-edge fade — price went below yesterday's VAL and a minute closed back above → entry, stop beyond the low
       −0.1 ATR, target yesterday's POC (≥ 1R);
    S3 VWAP trend pullback — from 9:45, VWAP rising over 15 minutes and price above it ≥ 10 of 15 minutes; a minute
       touches VWAP and closes above → entry, stop beyond the low −0.1 ATR, target 2R; one trade per side per day;
    S4 value area acceptance — two consecutive 5m closes above yesterday's VAH → entry, stop beyond the low of those two candles,
       target 2R; one per day per side;
    S5 naked-POC magnet — yesterday's POC untouched and above price; a minute closed above VWAP after being
       below → entry toward the POC, stop beyond the 5-minute low, target the POC (≥ 1R).
Each has a "+ delta" variant: the delta proxy of the signal minute in the trade direction.
Common: stop at least 0.02% of price (NQ ~5 pt, ES ~1.3 pt); time exit at 11:30; stop and target in the same minute =
stop; CME costs 0.4 bp round trip; search — 2023–2024, validation — 2025–2026.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka  # noqa: E402

STEP = {"NQ": 5.0, "ES": 1.0}
BP = 0.4
E0, E1, TX = 575, 660, 690          # entries 9:35–11:00, exit 11:30


def sim(h, l, c, i, d, e, stop, tgt, end):
    """Entry at the close of minute i. → R before costs."""
    R = (e - stop) * d
    for k in range(i + 1, end + 1):
        if (l[k] <= stop) if d > 0 else (h[k] >= stop):
            return -1.0
        if (h[k] >= tgt) if d > 0 else (l[k] <= tgt):
            return (tgt - e) * d / R
    return (c[end] - e) * d / R


def run(sym):
    D = duka.load(sym)
    o, h, l, c, v, mins, atr, t = D["o"], D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rng = np.where(h > l, h - l, np.nan)
    dproxy = v * np.nan_to_num((2 * (c - l) / rng - 1))

    if __import__("os").environ.get("QM_DELTA") == "real":      # real CME tape delta only (2026, NY 9:30–11:00); no proxy
        dproxy = D.get("delta", np.full(len(c), np.nan))
    rows, prev = [], None
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            prev = None
            continue
        s = slice(i0, end + 1)
        tp = (h[s] + l[s] + c[s]) / 3
        vv = np.maximum(v[s], 1e-9)
        cv = np.cumsum(vv); vw = np.cumsum(tp * vv) / cv
        sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
        b = np.floor(tp / STEP[sym]).astype(np.int64); u, inv = np.unique(b, return_inverse=True)
        vol = np.bincount(inv, vv); order = np.argsort(-vol)
        cum = np.cumsum(vol[order]) / vol.sum(); va = u[order[: np.searchsorted(cum, .7) + 1]]
        today = dict(poc=(u[np.argmax(vol)] + .5) * STEP[sym], vah=(va.max() + 1) * STEP[sym], val=va.min() * STEP[sym], hi=h[s].max(), lo=l[s].min())
        if prev is not None:
            day = int(t[i0] // 86_400_000)
            P = prev
            # is yesterday's POC naked at the open: untouched overnight
            on = slice(prev["end"] + 1, i0)
            naked = not (l[on].min() <= P["poc"] <= h[on].max()) if i0 > prev["end"] + 1 else False
            used = set()
            ex_lo = ex_hi = None
            for k in range(i0 + 5, i0 + 91):                   # 9:35–11:00
                j = k - i0
                A = atr[k]
                if not np.isfinite(A) or A <= 0:
                    continue
                minR = 2e-4 * c[k]
                endk = min(i0 + (TX - 570), end)

                def add(name, d, stop, tgt):
                    R = (c[k] - stop) * d
                    if not np.isfinite(dproxy[k]):
                        return
                    if R < minR or (tgt - c[k]) * d < R * (1.0 if name in ("S1", "S2", "S5") else 0) or (tgt - c[k]) * d <= 0:
                        return
                    r = sim(h, l, c, k, d, c[k], stop, tgt, endk) - BP * 1e-4 * c[k] / R
                    rows.append(dict(sym=sym, t=int(t[k]), day=day, strat=name, side=d, r=r, R=R,
                                     dpos=bool(dproxy[k] * d > 0), minute=int(mins[k])))
                # S1 VWAP ±2σ
                lo_b, hi_b = vw[j] - 2 * sd[j], vw[j] + 2 * sd[j]
                plo, phi = vw[j - 1] - 2 * sd[j - 1], vw[j - 1] + 2 * sd[j - 1]
                if c[k - 1] < plo:
                    ex_lo = min(ex_lo, l[k - 1]) if ex_lo is not None else l[k - 1]
                if c[k - 1] > phi:
                    ex_hi = max(ex_hi, h[k - 1]) if ex_hi is not None else h[k - 1]
                if c[k - 1] < plo and c[k] > lo_b and ("S1", 1) not in used:
                    add("S1", 1, min(ex_lo, l[k]) - .1 * A, vw[j]); used.add(("S1", 1)); ex_lo = None
                if c[k - 1] > phi and c[k] < hi_b and ("S1", -1) not in used:
                    add("S1", -1, max(ex_hi, h[k]) + .1 * A, vw[j]); used.add(("S1", -1)); ex_hi = None
                # S2 VA-edge fade
                lowk = l[i0:k + 1].min(); highk = h[i0:k + 1].max()
                if l[k] < P["val"] < c[k] and ("S2", 1) not in used:
                    add("S2", 1, l[k] - .1 * A, P["poc"]); used.add(("S2", 1))
                if h[k] > P["vah"] > c[k] and ("S2", -1) not in used:
                    add("S2", -1, h[k] + .1 * A, P["poc"]); used.add(("S2", -1))
                # S3 VWAP trend pullback
                if j >= 15:
                    slope = vw[j] - vw[j - 15]
                    above = np.sum(c[k - 15:k] > vw[j - 15:j]); below = 15 - above
                    if slope > 0 and above >= 10 and l[k] <= vw[j] < c[k] and ("S3", 1) not in used:
                        add("S3", 1, l[k] - .1 * A, c[k] + 2 * (c[k] - (l[k] - .1 * A))); used.add(("S3", 1))
                    if slope < 0 and below >= 10 and h[k] >= vw[j] > c[k] and ("S3", -1) not in used:
                        add("S3", -1, h[k] + .1 * A, c[k] - 2 * ((h[k] + .1 * A) - c[k])); used.add(("S3", -1))
                # S4 value area acceptance: two consecutive 5m closes above the VAH (checked at each 5m close)
                if j % 5 == 4 and j >= 9:
                    c5a, c5b = c[k - 5], c[k]
                    lo10, hi10 = l[k - 9:k + 1].min(), h[k - 9:k + 1].max()
                    if c5a > P["vah"] and c5b > P["vah"] and ("S4", 1) not in used:
                        st = lo10 - .1 * A; add("S4", 1, st, c[k] + 2 * (c[k] - st)); used.add(("S4", 1))
                    if c5a < P["val"] and c5b < P["val"] and ("S4", -1) not in used:
                        st = hi10 + .1 * A; add("S4", -1, st, c[k] - 2 * (st - c[k])); used.add(("S4", -1))
                # S5 naked-POC magnet
                if naked and ("S5", 0) not in used:
                    if P["poc"] > c[k] and c[k - 1] <= vw[j - 1] and c[k] > vw[j] and P["poc"] > highk:
                        add("S5", 1, l[k - 4:k + 1].min() - .1 * A, P["poc"]); used.add(("S5", 0))
                    elif P["poc"] < c[k] and c[k - 1] >= vw[j - 1] and c[k] < vw[j] and P["poc"] < lowk:
                        add("S5", -1, h[k - 4:k + 1].max() + .1 * A, P["poc"]); used.add(("S5", 0))
        today["end"] = end
        prev = today
    return pd.DataFrame(rows)


NAMES = {"S1": "VWAP ±2σ → reversion to VWAP", "S2": "Fade from yesterday's VA edge → POC", "S3": "VWAP trend pullback, 2R",
         "S4": "Acceptance beyond yesterday's VA, 2R", "S5": "Yesterday's naked-POC magnet"}


def st(q):
    if len(q) < 25:
        return f"n={len(q):>4}  too few trades"
    g = q.groupby(["sym", "day"]).r.sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0
    w, ls = q.r[q.r > 0].sum(), -q.r[q.r < 0].sum()
    eq = np.cumsum(q.sort_values("t").r.to_numpy()) * .5
    dd = (eq - np.maximum.accumulate(np.maximum(eq, 0))).min()
    return f"n={len(q):>4} {q.r.mean():+.2f}R (t {t:+.1f}) win {np.mean(q.r > 0):.0%} PF {w / ls if ls else np.inf:.2f} total {eq[-1]:+.0f}% DD {dd:.0f}%"


if __name__ == "__main__":
    p = ROOT / "data-cache" / ("m39_trades" + ("_" + duka.SOURCE if duka.SOURCE != "duka" else "") + ("_realdelta" if __import__("os").environ.get("QM_DELTA") == "real" else "") + ".pkl")
    T = pd.read_pickle(p) if p.exists() else pd.concat([run(s) for s in ("NQ", "ES")])
    T.to_pickle(p)
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    wk = (T.t.max() - T.t.min()) / 1000 / 86400 / 7
    for s_, nm in NAMES.items():
        q0 = T[T.strat == s_]
        print(f"\n== {s_} · {nm} · {len(q0) / wk:.1f} trades a week (NQ+ES) · median stop NQ {q0[q0.sym == 'NQ'].R.median():.1f} pt, ES {q0[q0.sym == 'ES'].R.median():.1f} pt")
        for lab, mk in (("all", q0.r == q0.r), ("+ delta with the trade", q0.dpos), ("delta against", ~q0.dpos)):
            for per, pm in (("2023–24", q0.t < SP), ("2025–26", q0.t >= SP)):
                q = q0[mk & pm]
                print(f"  {lab:<20} {per}  {st(q)}  ·  NQ {q[q.sym == 'NQ'].r.mean():+.2f} ES {q[q.sym == 'ES'].r.mean():+.2f}")
