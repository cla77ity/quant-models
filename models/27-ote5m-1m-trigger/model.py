"""
27 · OTE on 5m (model 25 base) + a 1m entry trigger, minimum RR 3.   Run:  python models/27-ote5m-1m-trigger/model.py

Base (long; short mirrored, NY AM 9:30–11:00): 5m impulse = low O → high X within 4 hours (X − O ≥ 2 ATR 5m), level
0.618 not yet touched, a CE of an untouched 5m/15m/1H/4H FVG/OB/RB within 0.15 ATR(5m) of it, 4H trend in the trade direction.
The entry moves to 1m — two variants:
    A · "resting limit": a 1m OB (bearish candle) or RB (lower wick ≥ 50%) inside the 5m impulse with its proximal edge
        in 0.618–0.705; limit at the proximal edge (the one closest to price), stop beyond the distal edge;
    B · "touch + confirmation": price touches 0.618 → within 30 minutes a 1m close above the last
        1m swing high before the touch low (MSS) → limit at the proximal edge of the last bearish 1m OB before the break
        (or an RB at the touch low), stop beyond its distal edge; cancelled if price drops below 0.79 or 20 minutes pass before the fill.
Targets — at least 3R: "3R" fixed; "liq.≥3R" — the first liquidity (impulse high, session highs, PDH, 15m/1H swings)
no closer than 3R, otherwise 3R; "high ≥3R" — the impulse high, traded only if it is ≥ 3R away.
Fills and path on 1m; stop and target in the same minute = stop; exit 15:55. Comparison — model 25 (stop under 0.79).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m25_for_27", ROOT / "models/25-ote-impulse-conf/model.py")
m25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m25)
m22, m21, m19 = m25.m22, m25.m21, m25.m19
KZ0, KZ1, LOOK = 570, 660, 48
NEED_TREND = True                 # False — neutral bias: trades both ways without the 4H trend filter (model 36)


def triggers_1m(W, a, b):
    """1m OBs and RBs within minutes [a, b]: list of (kind, minute, proximal edge, distal edge)."""
    o, h, l, c = W["o"], W["h"], W["l"], W["c"]
    k = np.arange(a, b + 1)
    bl = np.minimum(o[k], c[k])
    rg = h[k] - l[k]
    rbm = (rg > 0) & (bl - l[k] >= 0.5 * rg)
    out = [("OB", int(x), h[x], l[x]) for x in k[c[k] < o[k]]]
    out += [("RB", int(x), b_, l[x]) for x, b_ in zip(k[rbm], bl[rbm])]
    return out


def record(W, P, sym, f, e, stop, X, d, variant, kind, extra):
    H1, L1, C1, mins = W["h"], W["l"], W["c"], W["min"]
    R = e - stop
    mfe, stopped, endR = m25.path(H1, L1, C1, mins, f, e, stop, len(C1))
    tg = m21.targets(W, P, f, e, X, d)
    liq3 = next(((x - e) / R for x in tg if (x - e) / R >= 3), 3.0)
    return dict(sym=sym, side=W["side"], t=int(W["t"][f]), day=d, variant=variant, kind=kind, R=R, c1=1e-4 * abs(e) / R,
                mfe=mfe, stopped=stopped, endR=endR, XR=(X - e) / R, liq3=liq3, e_w=e, stop_w=stop, X_w=X, **extra)


def collect(W, sym):
    P = m21.prepare(W)
    P20 = P["P20"]
    P19 = P20["P19"]
    B = P19["B5"]
    h5, l5, last = B["h"], B["l"], B["last"]
    A5 = P19["atr5"]
    H1, L1, C1, mins, t = W["h"], W["l"], W["c"], W["min"], W["t"]
    ph1 = P20["E"]["1m"]["ph"]
    dk = P19["dk"]
    NB = len(B["c"])
    out, done = [], set()
    for j in range(LOOK + 2, NB - 1):
        if not (KZ0 - 5 <= mins[last[j]] < KZ1 - 1):
            continue
        A = A5[j]
        if not np.isfinite(A) or A <= 0:
            continue
        a = j - LOOK
        iX = a + int(np.argmax(h5[a:j + 1]))
        if iX == j or iX <= a:
            continue
        iO = a + int(np.argmin(l5[a:iX + 1]))
        if iO == iX or (iO, iX) in done:
            continue
        X, O = h5[iX], l5[iO]
        s = X - O
        if s < 2 * A:
            continue
        e618, e705, e79 = X - 0.618 * s, X - 0.705 * s, X - 0.79 * s
        pb = l5[iX + 1:j + 1].min()
        if pb <= e618:
            continue
        now = last[j]
        tol = 0.15 * A
        if not m19.active(P19, now, t[now], e618 - tol, e618 + tol):
            continue
        tr4 = bool(m21.trend_at(P20["H"]["4h"], now + 1))
        if NEED_TREND and not tr4:
            continue
        mm = np.arange(last[j] + 1, last[j + 1] + 1)
        mm = mm[(mins[mm] >= KZ0) & (mins[mm] < KZ1)]
        nh = np.flatnonzero(H1[mm] > X)
        if len(nh):
            mm = mm[:nh[0]]
        if not len(mm):
            continue
        d = dk[now]
        mX = last[iX]                                            # minute at the end of the 5m candle with the high
        a1 = last[iO - 1] + 1
        pb1 = L1[mX + 1:now + 1].min() if now > mX else np.inf
        # ---------- A: 1m trigger in 0.618–0.705, resting limit
        cand = [(k_, x, p_, f_) for k_, x, p_, f_ in triggers_1m(W, a1, mX)
                if e705 <= p_ <= e618 and p_ < pb1 and f_ < p_ and p_ - f_ >= 1e-4 * abs(p_)]
        if cand and ("A", iO, iX) not in done:
            k_, x, prox, far = max(cand, key=lambda q: q[2])
            hit = np.flatnonzero(L1[mm] < prox)
            if len(hit):
                done.add(("A", iO, iX))
                out.append(record(W, P, sym, int(mm[hit[0]]), prox, far, X, d, "A", k_, dict(minute=int(mins[mm[hit[0]]]), A5=A, tr4h=tr4)))
        # ---------- B: touch of 0.618 → 1m MSS → limit at the reversal OB/RB
        if ("B", iO, iX) in done:
            continue
        th = np.flatnonzero(L1[mm] <= e618)
        if not len(th):
            continue
        done.add(("B", iO, iX))
        ft = int(mm[th[0]])
        end = min(ft + 30, len(C1) - 1)
        lowk, mss = ft, None
        for k in range(ft, end + 1):
            if mins[k] >= KZ1 or H1[k] > X or L1[k] < e79:
                break
            if L1[k] < L1[lowk]:
                lowk = k
            r_ = np.searchsorted(ph1, lowk) - 1
            while r_ >= 0 and ph1[r_] + 2 > k:
                r_ -= 1
            if r_ >= 0 and ph1[r_] >= mX - 5 and k > lowk and C1[k] > H1[ph1[r_]]:
                mss = k
                break
        if mss is None:
            continue
        trg = None
        for k in range(mss, max(lowk - 3, ft) - 1, -1):
            if C1[k] < W["o"][k]:
                trg = ("OB", H1[k], L1[k]); break
        if trg is None:
            bl = min(W["o"][lowk], C1[lowk])
            if H1[lowk] - L1[lowk] > 0 and bl - L1[lowk] >= 0.5 * (H1[lowk] - L1[lowk]):
                trg = ("RB", bl, L1[lowk])
        if trg is None or trg[1] - trg[2] < 1e-4 * abs(trg[1]) or trg[1] >= C1[mss]:
            continue
        kind, prox, far = trg
        for k in range(mss + 1, min(mss + 21, len(C1))):
            if mins[k] >= KZ1 or H1[k] > X or L1[k] < e79:
                break
            if L1[k] < prox:
                out.append(record(W, P, sym, k, prox, far, X, d, "B", kind, dict(minute=int(mins[k]), A5=A, tr4h=tr4)))
                break
    return out


def rows():
    p = ROOT / "data-cache" / "ote27_rows.pkl"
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


def outcome(df, tgt, bp=0.25):
    T = {"3": np.full(len(df), 3.0), "liq3": df["liq3"].to_numpy(), "leg3": df["XR"].to_numpy()}[tgt]
    win = df["mfe"].to_numpy() >= T
    r = np.where(win, T, np.where(df["stopped"].to_numpy(), -1.0, df["endR"].to_numpy()))
    return r - bp * df["c1"].to_numpy()


if __name__ == "__main__":
    df = rows()
    SP = m22.SPLIT
    wk = (df.t.max() - df.t.min()) / 1000 / 86400 / 7
    per = lambda d: {"NQ 2023–24": (d.sym == "NQ") & (d.t < SP), "NQ 2025–26": (d.sym == "NQ") & (d.t >= SP),
                     "ES 2023–24": (d.sym == "ES") & (d.t < SP), "ES 2025–26": (d.sym == "ES") & (d.t >= SP)}
    TG = {"3": "3R fixed", "liq3": "liq.≥3R", "leg3": "high ≥3R"}
    for v, label in (("A", "A · 1m trigger in 0.618–0.705, resting limit"), ("B", "B · touch 0.618 → 1m MSS → limit at OB/RB")):
        q0 = df[df.variant == v]
        print(f"\n== {label} · {len(q0[q0.sym == 'NQ']) / wk:.1f} trades/wk on NQ · median NQ stop {q0[q0.sym == 'NQ'].R.median():.1f} pt")
        print(f"  {'':<14}{'n':>5}" + "".join(f"{x:>15}" for x in TG.values()))
        for pn, mk in per(q0).items():
            q = q0[mk]
            cells = []
            for tg in TG:
                qq = q[q.XR >= 3] if tg == "leg3" else q
                cells.append(m22.cell(m22.daystat(qq, outcome(qq, tg))))
            print(f"  {pn:<14}{len(q):>5}" + "".join(f"{c:>15}" for c in cells))
        print("  Summary, 0.25% and 0.5% risk per trade:")
        for tg in ("3", "liq3"):
            for sym in ("NQ", "NQ+ES"):
                q = (q0 if sym == "NQ+ES" else q0[q0.sym == sym]).sort_values("t")
                r = outcome(q, tg)
                yrs = pd.to_datetime(q.t, unit="ms").dt.year.to_numpy()
                eq = np.cumsum(r)
                dd = (eq - np.maximum.accumulate(np.maximum(eq, 0))).min()
                by = " ".join(f"{y}:{r[yrs == y].mean():+.2f}R" for y in sorted(set(yrs)))
                print(f"    {TG[tg]:<9} {sym:<6} n={len(q)} {m22.cell(m22.daystat(q, r))} win {np.mean(r > 0):.0%}  "
                      f"account {eq[-1] * 0.25:+.1f}% / {eq[-1] * 0.5:+.1f}%  drawdown {dd * 0.25:.1f}% / {dd * 0.5:.1f}% | {by}")
    r25 = m25.view(m25.rows(), "79")
    r25 = r25[r25.tr4h]
    print("\n== For comparison — model 25 (limit at 0.618 on 5m, stop under 0.79), 3R target")
    for pn, mk in per(r25).items():
        q = r25[mk]
        print(f"  {pn:<14}{len(q):>5} {m22.cell(m22.daystat(q, m22.outcome(q, '3')))}")
