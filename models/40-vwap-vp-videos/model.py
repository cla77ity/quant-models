"""
40 · Rules from two scalping videos: "How I Scalp With VWAP" and "How I Scalp With Volume Profile". NQ and ES, 1m Dukascopy, 2023–2026.
Run:  python models/40-vwap-vp-videos/model.py

VWAP (session from 9:30 NY, ±1σ bands = "value area", ±2σ = extremes):
    rule 1 — wait an hour: entries from 10:30 to 13:00, exit by 14:00;
    day state: "rotation" — VWAP almost flat (|30-min change| < 0.3σ); "imbalance" — VWAP moving
    (≥ 0.3σ in 30 min) and price beyond ±1σ for ≥ 10 of 20 minutes;
    V1 rotation from ±1σ — in rotation a minute pierced −1σ and closed above → long; TP1 VWAP (50%, stop to break-even),
       TP2 +1σ; (short mirrored); rule 4 — no entries from VWAP itself;
    V2 ±2σ extremes — a pierce of −2σ and a close back inside → long; TP1 VWAP, TP2 +1σ;
    V3 level flip — in an upward imbalance a pullback to +1σ from above, a minute closed above → long, target 2R.
Volume profile (prior balance = yesterday's regular session, VAH/VAL/POC, 70%):
    rule 1 — profile balance only: yesterday counts as balance if the close is inside the VA and the VA covers
       ≥ 50% of the daily range (an "all days" variant checks whether the rule matters);
    P1 rotation — open inside the VA; a pierce of the VAL and a close above → long, TP1 POC (50%, break-even), TP2 VAH;
    P2 re-acceptance — open outside the VA; two consecutive 3-minute closes inside → toward the other edge:
       TP1 POC, TP2 the opposite edge; stop beyond the extreme of the last 6 minutes;
    P3 breakout and retest — two 5m closes beyond the VAH (acceptance), then a retest of the VAH from above within 60 minutes
       and a close above → long, target 2R;
    P4 failed auction — price from outside enters the VA but closes back outside within 5 minutes (not accepted) →
       trade away from the zone, target 2R.
    Entries 9:35–12:00, exit by 13:00.
Common: stop beyond the signal candle extreme −0.1 ATR(1m), at least 0.02% of price; stop and target in the same minute = stop;
CME costs 0.4 bp; one trade per setup at a time; each setup has a "+ delta" variant (proxy from the close location
in the range × volume, as in model 39). Periods: 2023–24 and 2025–26.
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
    """Entry at the close of i. exits: [(price, share)...], after the first partial target the stop goes to break-even.
    → (R before costs, exit index)."""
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


def run(sym):
    D = duka.load(sym)
    o, h, l, c, v, mins, atr, t = D["o"], D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rng = np.where(h > l, h - l, np.nan)
    dprox = v * np.nan_to_num(2 * (c - l) / rng - 1)

    if __import__("os").environ.get("QM_DELTA") == "real":      # real CME tape delta only (2026, NY 9:30–11:00); no proxy
        dprox = D.get("delta", np.full(len(c), np.nan))
    rows, prev = [], None
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            prev = None; continue
        s = slice(i0, end + 1)
        tp = (h[s] + l[s] + c[s]) / 3; vv = np.maximum(v[s], 1e-9)
        cv = np.cumsum(vv); vw = np.cumsum(tp * vv) / cv
        sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
        b = np.floor(tp / STEP[sym]).astype(np.int64); u, inv = np.unique(b, return_inverse=True)
        vol = np.bincount(inv, vv); order = np.argsort(-vol); cum = np.cumsum(vol[order]) / vol.sum()
        va = u[order[: np.searchsorted(cum, .7) + 1]]
        today = dict(poc=(u[np.argmax(vol)] + .5) * STEP[sym], vah=(va.max() + 1) * STEP[sym], val=va.min() * STEP[sym],
                     hi=h[s].max(), lo=l[s].min(), cl=c[end], end=end)
        if prev is None:
            prev = today; continue
        P = prev
        bal = bool(P["val"] <= P["cl"] <= P["vah"] and (P["vah"] - P["val"]) >= .5 * (P["hi"] - P["lo"]))
        day = int(t[i0] // 86_400_000)
        busy = {}
        open_in = P["val"] <= c[i0] <= P["vah"]
        acc = {1: None, -1: None}               # time of acceptance beyond an edge (for P3)
        for k in range(i0 + 5, i0 + 211):        # 9:35–13:00
            j = k - i0
            A = atr[k]
            if not np.isfinite(A) or A <= 0:
                continue
            minR = 2e-4 * c[k]

            def add(name, d, stop, exits, endk):
                if busy.get(name, -1) >= k:
                    return
                e = c[k]; R = (e - stop) * d
                if not np.isfinite(dprox[k]) or R < minR or (exits[0][0] - e) * d <= 0:
                    return
                r, kx = simx(h, l, c, k, d, e, stop, exits, endk)
                busy[name] = kx
                rows.append(dict(sym=sym, t=int(t[k]), day=day, strat=name, side=d, r=r - BP * 1e-4 * e / R, R=R,
                                 dpos=bool(dprox[k] * d > 0), bal=bal, minute=int(mins[k])))
            # ---------- VWAP (from 10:30)
            if 60 <= j <= 210:
                endv = min(i0 + 270, end)
                slope = (vw[j] - vw[j - 30]) / max(sd[j], 1e-9)
                lo1, hi1, lo2, hi2 = vw[j] - sd[j], vw[j] + sd[j], vw[j] - 2 * sd[j], vw[j] + 2 * sd[j]
                rot = abs(slope) < .3
                if rot and l[k] <= lo1 < c[k] and c[k] < vw[j]:
                    add("V1", 1, l[k] - .1 * A, [(vw[j], .5), (hi1, 1)], endv)
                if rot and h[k] >= hi1 > c[k] and c[k] > vw[j]:
                    add("V1", -1, h[k] + .1 * A, [(vw[j], .5), (lo1, 1)], endv)
                if l[k] <= lo2 < c[k]:
                    add("V2", 1, l[k] - .1 * A, [(vw[j], .5), (hi1, 1)], endv)
                if h[k] >= hi2 > c[k]:
                    add("V2", -1, h[k] + .1 * A, [(vw[j], .5), (lo1, 1)], endv)
                out_up = np.sum(c[k - 20:k] > (vw[j - 20:j] + sd[j - 20:j])); out_dn = np.sum(c[k - 20:k] < (vw[j - 20:j] - sd[j - 20:j]))
                if slope >= .3 and out_up >= 10 and l[k] <= hi1 < c[k]:
                    st = l[k] - .1 * A; add("V3", 1, st, [(c[k] + 2 * (c[k] - st), 1)], endv)
                if slope <= -.3 and out_dn >= 10 and h[k] >= lo1 > c[k]:
                    st = h[k] + .1 * A; add("V3", -1, st, [(c[k] - 2 * (st - c[k]), 1)], endv)
            # ---------- prior-balance profile (9:35–12:00)
            if j <= 150:
                endp = min(i0 + 210, end)
                VAH, VAL, POC = P["vah"], P["val"], P["poc"]
                if open_in:
                    if l[k] <= VAL < c[k] < POC:
                        add("P1", 1, l[k] - .1 * A, [(POC, .5), (VAH, 1)], endp)
                    if h[k] >= VAH > c[k] > POC:
                        add("P1", -1, h[k] + .1 * A, [(POC, .5), (VAL, 1)], endp)
                else:
                    if j % 3 == 2 and j >= 8:
                        c1, c2 = c[k - 3], c[k]
                        if c[i0] > VAH and VAL < c1 < VAH and VAL < c2 < VAH and c2 > POC:
                            add("P2", -1, h[k - 5:k + 1].max() + .1 * A, [(POC, .5), (VAL, 1)], endp)
                        if c[i0] < VAL and VAL < c1 < VAH and VAL < c2 < VAH and c2 < POC:
                            add("P2", 1, l[k - 5:k + 1].min() - .1 * A, [(POC, .5), (VAH, 1)], endp)
                if j % 5 == 4 and j >= 9:
                    if c[k - 5] > VAH and c[k] > VAH and acc[1] is None:
                        acc[1] = k
                    if c[k - 5] < VAL and c[k] < VAL and acc[-1] is None:
                        acc[-1] = k
                if acc[1] is not None and 0 < k - acc[1] <= 60 and l[k] <= VAH + .1 * A and c[k] > VAH:
                    st = l[k] - .1 * A; add("P3", 1, st, [(c[k] + 2 * (c[k] - st), 1)], endp)
                if acc[-1] is not None and 0 < k - acc[-1] <= 60 and h[k] >= VAL - .1 * A and c[k] < VAL:
                    st = h[k] + .1 * A; add("P3", -1, st, [(c[k] - 2 * (st - c[k]), 1)], endp)
                # P4: outside above, came inside, closed back above the VAH within 5 minutes (without two closes inside)
                if j >= 6 and c[k - 6] > VAH and l[k - 5:k + 1].min() < VAH and c[k] > VAH and np.sum(c[k - 5:k] < VAH) <= 1:
                    st = l[k - 5:k + 1].min() - .1 * A; add("P4", 1, st, [(c[k] + 2 * (c[k] - st), 1)], endp)
                if j >= 6 and c[k - 6] < VAL and h[k - 5:k + 1].max() > VAL and c[k] < VAL and np.sum(c[k - 5:k] > VAL) <= 1:
                    st = h[k - 5:k + 1].max() + .1 * A; add("P4", -1, st, [(c[k] - 2 * (st - c[k]), 1)], endp)
        prev = today
    return pd.DataFrame(rows)


NAMES = {"V1": "VWAP · rotation from ±1σ (TP1 VWAP, TP2 the other band)", "V2": "VWAP · ±2σ extremes (TP1 VWAP, TP2 ±1σ)",
         "V3": "VWAP · flip: pullback to ±1σ in an imbalance, 2R", "P1": "Profile · rotation inside yesterday's VA",
         "P2": "Profile · back into the VA → the other edge", "P3": "Profile · VA breakout and retest, 2R", "P4": "Profile · failed auction, 2R"}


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
    p = ROOT / "data-cache" / ("m40_trades" + ("_" + duka.SOURCE if duka.SOURCE != "duka" else "") + ("_realdelta" if __import__("os").environ.get("QM_DELTA") == "real" else "") + ".pkl")
    T = pd.read_pickle(p) if p.exists() else pd.concat([run(s) for s in ("NQ", "ES")])
    T.to_pickle(p)
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    wk = (T.t.max() - T.t.min()) / 1000 / 86400 / 7
    for s_, nm in NAMES.items():
        q0 = T[T.strat == s_]
        if q0.empty:
            print(f"\n== {s_} · {nm}: no trades"); continue
        print(f"\n== {s_} · {nm} · {len(q0) / wk:.1f}/wk (NQ+ES) · median stop NQ {q0[q0.sym == 'NQ'].R.median():.1f} pt, ES {q0[q0.sym == 'ES'].R.median():.1f} pt")
        vari = [("all", q0.r == q0.r), ("+ delta with the trade", q0.dpos), ("delta against", ~q0.dpos)]
        if s_.startswith("P"):
            vari += [("prior day balanced only", q0.bal), ("prior day NOT balanced", ~q0.bal)]
        for lab, mk in vari:
            for per, pm in (("2023–24", q0.t < SP), ("2025–26", q0.t >= SP)):
                q = q0[mk & pm]
                print(f"  {lab:<20} {per}  {st(q)}  ·  NQ {q[q.sym == 'NQ'].r.mean():+.2f} ES {q[q.sym == 'ES'].r.mean():+.2f}")
