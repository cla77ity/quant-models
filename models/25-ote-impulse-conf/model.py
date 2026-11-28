"""
25 · Entry straight from the impulse: limit at 0.618 + ≥ 1 supporting confluence, 4H bias (research version).
Run:  python models/25-ote-impulse-conf/model.py

Long (short mirrored), everything on 5m, fills and trade path on 1m, NY AM 9:30–11:00:
    • impulse = low O → high X of 5m candles over the last 4 hours, X − O ≥ 2 ATR(5m), pullback started, 0.618 not yet touched;
    • limit exactly at 0.618 = X − 0.618·(X − O);
    • confluence: CE of an untouched PD array (FVG / OB / RB) on 5m, 15m, 1H or 4H within 0.15 ATR(5m) of the level;
      the number of such timeframes is recorded (≥ 1 required);
    • stop: variant "79" — 0.1 ATR below 0.79; variant "low" — 0.1 ATR below the impulse low;
    • targets: 2R, 3R, impulse high, liquidity ≥ 2R; exit 15:55;
    • 4H bias: tables use the 4H trend; no bias as a control.
Comparison: entry at the proximal edge of an OB/RB in 0.618–0.705 with ≥ 1 confluence (from model 23), also with the 4H trend.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m23_for_25", ROOT / "models/23-ote-5m/model.py")
m23 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m23)
m22, m21, m19 = m23.m22, m23.m21, m23.m19
KZ0, KZ1, LOOK = 570, 660, 48


def path(H1, L1, C1, mins, f, e, stop, N):
    """MFE before the stop (in R), whether the stop was hit, result at 15:55."""
    R = e - stop
    mfe, q = 0.0, f
    while q < N:
        if L1[q] <= stop:
            return mfe, True, -1.0
        if q > f:
            mfe = max(mfe, (H1[q] - e) / R)
            if 955 <= mins[q] < 1200:
                return mfe, False, (C1[q] - e) / R
        q += 1
    return mfe, False, (C1[-1] - e) / R


def collect(W, sym):
    P = m21.prepare(W)
    P20 = P["P20"]
    P19 = P20["P19"]
    B = P19["B5"]
    h, l, last = B["h"], B["l"], B["last"]
    A5 = P19["atr5"]
    H1, L1, C1, mins, t = W["h"], W["l"], W["c"], W["min"], W["t"]
    dk = P19["dk"]
    N, NB = len(C1), len(B["c"])
    out, seen = [], set()
    for j in range(LOOK + 2, NB - 1):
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
        if iO == iX:
            continue
        X, O = h[iX], l[iO]
        s = X - O
        if s < 2 * A or (iO, iX) in seen:
            continue
        e = X - 0.618 * s
        pb = l[iX + 1:j + 1].min()
        if pb <= e:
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
        tol = 0.15 * A
        zones = m19.active(P19, now, t[now], e - tol, e + tol)
        tfs = sorted({z[1] for z in zones})
        if not tfs:
            continue                                         # no supporting confluence — no entry
        seen.add((iO, iX))
        f = int(mm[hit[0]])
        d = dk[now]
        sd = W["side"]                                       # prices below are real-world (mirroring undone for shorts)
        row = dict(sym=sym, side=sd, t=int(t[f]), day=d, conf=len(tfs), tfs=",".join(tfs), minute=int(mins[f]),
                   legA=s / A, tr4h=m21.trend_at(P20["H"]["4h"], f), tr1h=m21.trend_at(P20["H"]["1h"], f),
                   px_e=sd * e, px_X=sd * X, px_O=sd * O, px_stop=sd * (X - 0.79 * s - 0.1 * A), A5=A,
                   t_O=int(t[last[iO]]), t_X=int(t[last[iX]]),
                   zones=";".join(f"{tf} {kd} CE {sd * ce:.2f}" for ce, tf, kd in zones))
        tg = m21.targets(W, P, f, e, X, d)
        for sname, stop in (("79", X - 0.79 * s - 0.1 * A), ("low", O - 0.1 * A)):
            R = e - stop
            mfe, stopped, endR = path(H1, L1, C1, mins, f, e, stop, N)
            row.update({f"R_{sname}": R, f"c1_{sname}": 1e-4 * abs(e) / R, f"mfe_{sname}": mfe, f"stopped_{sname}": stopped,
                        f"endR_{sname}": endR, f"XR_{sname}": (X - e) / R, f"liqR_{sname}": ((tg[0] - e) / R) if tg else np.nan})
        out.append(row)
    return out


def rows():
    p = ROOT / "data-cache" / "ote25_rows.pkl"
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


def view(df, sname):
    """Map the chosen stop's columns into the model 22 format (for outcome / daystat)."""
    return df.assign(R=df[f"R_{sname}"], c1=df[f"c1_{sname}"], mfe=df[f"mfe_{sname}"], stopped=df[f"stopped_{sname}"],
                     endR=df[f"endR_{sname}"], XR=df[f"XR_{sname}"], liqR=df[f"liqR_{sname}"])


if __name__ == "__main__":
    df = rows()
    SP = m22.SPLIT
    TG = ["2", "3", "leg", "liq"]
    names = {"2": "2R", "3": "3R", "leg": "impulse high", "liq": "liq.≥2R"}
    per = lambda d: {"NQ 2023–24": (d.sym == "NQ") & (d.t < SP), "NQ 2025–26": (d.sym == "NQ") & (d.t >= SP),
                     "ES 2023–24": (d.sym == "ES") & (d.t < SP), "ES 2025–26": (d.sym == "ES") & (d.t >= SP)}
    wk = (df.t.max() - df.t.min()) / 1000 / 86400 / 7
    for sname, label in (("79", "stop under 0.79"), ("low", "stop beyond the impulse low")):
        for bname, bm in (("with the 4H trend", df.tr4h), ("no bias (control)", df.tr4h | ~df.tr4h)):
            v = view(df[bm], sname)
            print(f"\n== Limit 0.618 + ≥1 confluence · {label} · {bname} · {len(v[v.sym == 'NQ']) / wk:.1f} trades/wk on NQ")
            print(f"  {'':<14}{'n':>5}" + "".join(f"{names[x]:>15}" for x in TG) + f"{'median stop':>15}")
            for pn, mk in per(v).items():
                q = v[mk]
                print(f"  {pn:<14}{len(q):>5}" + "".join(f"{m22.cell(m22.daystat(q, m22.outcome(q, x))):>15}" for x in TG) + f"{q.R.median():>13.1f} pt")
    v = view(df[df.tr4h], "79")
    print("\n== Number of confluences (stop under 0.79, 4H trend, target liq.≥2R)")
    for c in (1, 2, 3):
        q = v[(v.conf == c) if c < 3 else (v.conf >= 3)]
        print(f"  {'≥3' if c == 3 else c} TF: " + " | ".join(f"{pn} n={mk.sum()} {m22.cell(m22.daystat(q[mk], m22.outcome(q[mk], 'liq')))}" for pn, mk in per(q).items()))
    r23 = m23.rows()
    ob = r23[(r23.lv >= 0.618) & (r23.lv <= 0.705) & r23.kind.isin(["OB", "RB"]) & (r23.conf >= 1) & r23.tr4h]
    print(f"\n== Comparison: OB/RB in 0.618–0.705 + ≥1 confluence 15m/1H/4H, 4H trend, stop beyond the trigger")
    print(f"  {'':<14}{'n':>5}" + "".join(f"{names[x]:>15}" for x in TG))
    for pn, mk in per(ob).items():
        q = ob[mk]
        print(f"  {pn:<14}{len(q):>5}" + "".join(f"{m22.cell(m22.daystat(q, m22.outcome(q, x))):>15}" for x in TG))
