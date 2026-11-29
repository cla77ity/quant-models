"""
41 · AMT + VWAP rules with a 4-day value filter (research version): two VWAP setups and session scalping rules.
NQ and ES, 1m Dukascopy, 2023–2026.  Run:  python models/41-orochi-vwap-amt/model.py

Difference from model 40 (same setups there, but without context):
    1) HIGHER-TIMEFRAME CONTEXT — a 4-day composite profile (4 prior regular sessions combined, VA 70%).
       Open above the 4d VAH → bullish context, longs only; below the 4d VAL → bearish, shorts only; inside → rotation, both sides.
    2) VWAP STATE via acceptance: two consecutive 5m closes above +1σ → "uptrend" (the band flips
       to support); two below −1σ → "downtrend"; two inside ±1σ → "rotation".
Setups (long; short mirrored), entries 9:45–13:00 NY, exit by 15:00:
    O1 rotation — "rotation" state, a minute pierced −1σ (or −2σ, the "rotational extreme") and closed above −1σ →
       long; TP1 VWAP 50% and stop to break-even (the "scratch"), TP2 +1σ;
    O2 trend — "uptrend" state, pullback: a minute pierced +1σ from above and closed above → long; target +2σ
       (if it is < 1.5R away — target 1.5R); a second variant O2·2R — fixed 2R.
Stop beyond the signal-minute extreme −0.1 ATR(1m), at least 0.02% of price; CME costs 0.4 bp; one trade per setup
at a time. Each: "no context" / "with context" / "against context", + delta proxy as in 39–40.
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


def simx(h, l, c, i, d, e, stop, exits, end):
    """Entry at the close of i. exits: [(price, share)...]; after the first partial target the stop goes to break-even."""
    R = (e - stop) * d
    left, res, k_ex, st = 1.0, 0.0, 0, stop
    for k in range(i + 1, end + 1):
        if (l[k] <= st) if d > 0 else (h[k] >= st):
            return res + left * (st - e) * d / R, k
        while k_ex < len(exits) and ((h[k] >= exits[k_ex][0]) if d > 0 else (l[k] <= exits[k_ex][0])):
            frac = 1.0 if k_ex == len(exits) - 1 else exits[k_ex][1]
            part = min(left, frac)
            res += part * (exits[k_ex][0] - e) * d / R
            left -= part; k_ex += 1
            if len(exits) > 1:
                st = e
            if left <= 1e-9:
                return res, k
    return res + left * (c[end] - e) * d / R, end


def va_of(tp, vv, step):
    """Profile: (VAL, VAH, POC) at 70% of volume."""
    b = np.floor(tp / step).astype(np.int64); u, inv = np.unique(b, return_inverse=True)
    vol = np.bincount(inv, vv); order = np.argsort(-vol); cum = np.cumsum(vol[order]) / vol.sum()
    va = u[order[: np.searchsorted(cum, .7) + 1]]
    return va.min() * step, (va.max() + 1) * step, (u[np.argmax(vol)] + .5) * step


def run(sym):
    D = duka.load(sym)
    h, l, c, v, mins, atr, t = D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rng = np.where(h > l, h - l, np.nan)
    dprox = v * np.nan_to_num(2 * (c - l) / rng - 1)

    if __import__("os").environ.get("QM_DELTA") == "real":      # real CME tape delta only (2026, NY 9:30–11:00); no proxy
        dprox = D.get("delta", np.full(len(c), np.nan))
    rows, hist = [], []                      # hist: (tp, vv) of the prior consecutive sessions
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            hist = []; continue
        s = slice(i0, end + 1)
        tp = (h[s] + l[s] + c[s]) / 3; vv = np.maximum(v[s], 1e-9)
        if len(hist) >= 4:
            cval, cvah, _ = va_of(np.concatenate([x[0] for x in hist[-4:]]), np.concatenate([x[1] for x in hist[-4:]]), STEP[sym])
            bg = 1 if c[i0] > cvah else (-1 if c[i0] < cval else 0)
            day = int(t[i0] // 86_400_000)
            cv = np.cumsum(vv); vw = np.cumsum(tp * vv) / cv
            sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
            busy, state = {}, 0                 # state: 0 rotation, ±1 trend
            endx = min(i0 + 330, end)          # 15:00
            for k in range(i0 + 15, i0 + 211):  # 9:45–13:00
                j = k - i0
                A = atr[k]
                if not np.isfinite(A) or A <= 0 or sd[j] <= 0:
                    continue
                lo1, hi1, lo2, hi2 = vw[j] - sd[j], vw[j] + sd[j], vw[j] - 2 * sd[j], vw[j] + 2 * sd[j]
                if j % 5 == 4 and j >= 9:       # acceptance on 5m closes
                    a, b_ = j - 5, j
                    up = c[i0 + a] > vw[a] + sd[a] and c[k] > hi1
                    dn = c[i0 + a] < vw[a] - sd[a] and c[k] < lo1
                    ins = abs(c[i0 + a] - vw[a]) <= sd[a] and abs(c[k] - vw[b_]) <= sd[b_]
                    state = 1 if up else (-1 if dn else (0 if ins else state))
                minR = 2e-4 * c[k]

                def add(name, d, stop, exits):
                    if busy.get(name, -1) >= k:
                        return
                    e = c[k]; R = (e - stop) * d
                    if not np.isfinite(dprox[k]) or R < minR or (exits[0][0] - e) * d <= 0:
                        return
                    r, kx = simx(h, l, c, k, d, e, stop, exits, endx)
                    busy[name] = kx
                    rows.append(dict(sym=sym, t=int(t[k]), day=day, strat=name, side=d, r=r - BP * 1e-4 * e / R, R=R,
                                     dpos=bool(dprox[k] * d > 0), fon=("with context" if bg == d else ("against context" if bg == -d else "context rotation"))))
                if state == 0:
                    if l[k] <= lo1 < c[k] < vw[j]:
                        add("O1", 1, l[k] - .1 * A, [(vw[j], .5), (hi1, 1)])
                    if h[k] >= hi1 > c[k] > vw[j]:
                        add("O1", -1, h[k] + .1 * A, [(vw[j], .5), (lo1, 1)])
                elif state == 1 and l[k] <= hi1 < c[k]:
                    st = l[k] - .1 * A; R = c[k] - st
                    add("O2", 1, st, [(max(hi2, c[k] + 1.5 * R), 1)]); add("O2·2R", 1, st, [(c[k] + 2 * R, 1)])
                elif state == -1 and h[k] >= lo1 > c[k]:
                    st = h[k] + .1 * A; R = st - c[k]
                    add("O2", -1, st, [(min(lo2, c[k] - 1.5 * R), 1)]); add("O2·2R", -1, st, [(c[k] - 2 * R, 1)])
        hist.append((tp, vv)); hist = hist[-4:]
    return pd.DataFrame(rows)


NAMES = {"O1": "Rotation from ±1σ/±2σ → VWAP → the other band", "O2": "Trend: pullback to the flipped ±1σ → target ±2σ",
         "O2·2R": "Trend: pullback to the flipped ±1σ → 2R"}


def st(q):
    if len(q) < 25:
        return f"n={len(q):>4}  too few trades"
    g = q.groupby(["sym", "day"]).r.sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0
    w, ls = q.r[q.r > 0].sum(), -q.r[q.r < 0].sum()
    return f"n={len(q):>4} {q.r.mean():+.2f}R (t {t:+.1f}) win {np.mean(q.r > 0):.0%} PF {w / ls if ls else np.inf:.2f}"


if __name__ == "__main__":
    p = ROOT / "data-cache" / ("m41_trades" + ("_" + duka.SOURCE if duka.SOURCE != "duka" else "") + ("_realdelta" if __import__("os").environ.get("QM_DELTA") == "real" else "") + ".pkl")
    T = pd.read_pickle(p) if p.exists() else pd.concat([run(s) for s in ("NQ", "ES")])
    T.to_pickle(p)
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    wk = (T.t.max() - T.t.min()) / 1000 / 86400 / 7
    for s_, nm in NAMES.items():
        q0 = T[T.strat == s_]
        print(f"\n== {s_} · {nm} · {len(q0) / wk:.1f}/wk (NQ+ES) · median stop NQ {q0[q0.sym == 'NQ'].R.median():.1f} pt")
        vari = [("all", q0.r == q0.r), ("with 4d context", q0.fon == "with context"), ("context rotation", q0.fon == "context rotation"),
                ("against context", q0.fon == "against context"), ("with context + delta", (q0.fon == "with context") & q0.dpos)]
        for lab, mk in vari:
            for per, pm in (("2023–24", q0.t < SP), ("2025–26", q0.t >= SP)):
                q = q0[mk & pm]
                print(f"  {lab:<18} {per}  {st(q)}  ·  NQ {q[q.sym == 'NQ'].r.mean():+.2f} ES {q[q.sym == 'ES'].r.mean():+.2f}")
