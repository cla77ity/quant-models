"""
24 · 4H bias + 5m reversal + entry from 0.618–0.705.
Run:  python models/24-ote-618-rev/model.py

Long (short mirrored):
    • 4H bias: the last 4H structure break is up (longs only with it);
    • 5m reversal: wave = low O → high X over the last 4 hours (X − O ≥ 2 ATR 5m); the low O swept liquidity
      (PDL, Asia low, London low, an untaken 15m swing low), and the wave broke structure (above the swing high before the low);
    • entry — a limit in the discount of this reversal, 0.618–0.705:
        A (F618): exactly at 0.618, stop beyond the reversal low (−0.1 ATR);
        B (OB/RB): at the proximal edge of a 5m OB/RB inside 0.618–0.705, stop beyond the distal edge;
    • NY AM 9:30–11:00, fills and trade path on 1m; targets 2R / 3R / wave high / liquidity ≥ 2R; exit 15:55.
NQ 2023–2024 was partly seen (the 0.618–0.705 zone was found on it in model 23) — the honest check is NQ 2025–2026 and ES.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m23_for_24", ROOT / "models/23-ote-5m/model.py")
m23 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m23)
m22, m21, m20, m19 = m23.m22, m23.m21, m23.m20, m23.m19
KZ0, KZ1, LOOK = 570, 660, 48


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
        trig.append(("F618", -iO - 1, X - 0.618 * s, O - 0.1 * A))      # pure Fibonacci: limit at 0.618, stop beyond the reversal low
        d = dk[last[j]]
        for kind, kk, prox, far in trig:
            lv = (X - prox) / s
            key = (sym, W["side"], kind, kk)
            if not (0.618 - 1e-9 <= lv <= 0.705) or prox >= pb or far >= prox or key in seen:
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
    p = ROOT / "data-cache" / "ote24_rows.pkl"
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


def simulate(df, tgt, max_loss=3, stop_after_win=True):
    """Realistic trading per instrument: one position, ≤ max_loss losses a day, stop after a winner."""
    r = m22.outcome(df, tgt)
    d = df.assign(r=r).sort_values("t")
    out = []
    for (sym, day), g in d.groupby(["sym", "day"], sort=False):
        losses, won, busy_until = 0, False, -1
        for row in g.itertuples():
            if won or losses >= max_loss or row.t <= busy_until:
                continue
            out.append((row.t, sym, row.r))
            busy_until = row.t + 60 * 60_000        # rough: the next trade no earlier than an hour later (position busy)
            if row.r > 0: won = stop_after_win
            elif row.r < 0: losses += 1
    return pd.DataFrame(out, columns=["t", "sym", "r"])


if __name__ == "__main__":
    df = rows()
    SP = m22.SPLIT
    base = df[df.tr4h & df.swept & df.mss]
    parts = {"NQ 2023–24 (seen)": (base.sym == "NQ") & (base.t < SP), "NQ 2025–26": (base.sym == "NQ") & (base.t >= SP),
             "ES 2023–24": (base.sym == "ES") & (base.t < SP), "ES 2025–26": (base.sym == "ES") & (base.t >= SP)}
    names = {"2": "2R", "3": "3R", "leg": "wave high", "liq": "liq.≥2R"}
    TG = ["2", "3", "leg", "liq"]
    for vname, kinds in (("A · limit at 0.618, stop beyond the reversal low", ["F618"]), ("B · OB/RB in 0.618–0.705, stop beyond the trigger", ["OB", "RB"])):
        v = base[base.kind.isin(kinds)]
        print()
        print(f"== {vname}  (4H bias + sweep + MSS) · mean R per trade (t by day), costs {m22.BP} bp")
        print(f"  {'':<22}{'n':>5}" + "".join(f"{names[t]:>14}" for t in TG))
        for pn, mk in parts.items():
            s = v[mk.reindex(v.index, fill_value=False)]
            print(f"  {pn:<22}{len(s):>5}" + "".join(f"{m22.cell(m22.daystat(s, m22.outcome(s, tg))):>14}" for tg in TG))
        print(f"  median stop: NQ {v[v.sym == 'NQ'].R.median():.1f} pt, ES {v[v.sym == 'ES'].R.median():.2f} pt")
    print()
    print("== Control: the same entry without the 4H bias / without the reversal (OB/RB + F618 together, wave-high target)")
    for cname, mk in (("all: 4H bias + sweep + MSS", df.tr4h & df.swept & df.mss), ("no bias (sweep + MSS)", df.swept & df.mss),
                      ("4H bias without a sweep", df.tr4h), ("any entries in 0.618–0.705", df.kind.notna())):
        s = df[mk]
        row = []
        for pn, pm in (("NQ 23–24", (s.sym == "NQ") & (s.t < SP)), ("NQ 25–26", (s.sym == "NQ") & (s.t >= SP)),
                       ("ES 23–24", (s.sym == "ES") & (s.t < SP)), ("ES 25–26", (s.sym == "ES") & (s.t >= SP))):
            q = s[pm]; row.append(f"{pn} n={len(q)} {m22.cell(m22.daystat(q, m22.outcome(q, 'leg')))}")
        print(f"  {cname:<28} " + " | ".join(row))
    print()
    print("== Realistic NQ trading (day rules: ≤3 losses, stop after a winner; 0.5% risk → 1R = 0.5%)")
    for vname, kinds in (("A F618", ["F618"]), ("B OB/RB", ["OB", "RB"])):
        for tg in TG:
            s = simulate(base[(base.sym == "NQ") & base.kind.isin(kinds)], tg)
            if not len(s):
                continue
            r = s.r.to_numpy(); eq = np.cumsum(r) * 0.5
            yrs = pd.to_datetime(s.t, unit="ms").dt.year
            by = " ".join(f"{y}:{r[yrs.to_numpy() == y].sum() * 0.5:+.0f}%" for y in sorted(set(yrs)))
            wk = (df.t.max() - df.t.min()) / 1000 / 86400 / 7
            print(f"  {vname:<8} target {names[tg]:<10} {len(r) / wk:.1f}/wk  mean {r.mean():+.2f}R  account {eq[-1]:+.1f}%  "
                  f"drawdown {(eq - np.maximum.accumulate(np.maximum(eq, 0))).min():.1f}%  by year {by}")
