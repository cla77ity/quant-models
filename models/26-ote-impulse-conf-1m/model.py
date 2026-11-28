"""
26 · Same as model 25 but on 1m: 1m impulse, limit at 0.618 + ≥ 1 supporting confluence, 4H bias.
Run:  python models/26-ote-impulse-conf-1m/model.py

Long (short mirrored), NY AM 9:30–11:00:
    • impulse = low O → high X on 1m over the last hour (60 candles), X − O ≥ 2 ATR(1m), pullback started, 0.618 not yet touched;
    • limit at 0.618, placed at a minute's close and filled on the next one (if the impulse high was not exceeded);
    • confluence: CE of an untouched FVG / OB / RB on 5m, 15m, 1H or 4H within 0.15 ATR(1m) of the level (≥ 1 required);
    • stop "79": 0.1 ATR(1m) below 0.79; stop "low": 0.1 ATR below the impulse low;
    • targets 2R / 3R / impulse high / liquidity ≥ 2R; exit 15:55. Tables — with the 4H trend and without bias (control).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_spec = importlib.util.spec_from_file_location("m25_for_26", ROOT / "models/25-ote-impulse-conf/model.py")
m25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m25)
m22, m21, m19 = m25.m22, m25.m21, m25.m19
KZ0, KZ1, LOOK = 570, 660, 60


def collect(W, sym):
    P = m21.prepare(W)
    P20 = P["P20"]
    P19 = P20["P19"]
    h, l, c, atr, mins, t = W["h"], W["l"], W["c"], W["atr"], W["min"], W["t"]
    N = len(c)
    out = []
    for d, ix in sorted(P["days"].items()):
        seen = set()
        for j in ix:
            if j + 1 >= N or j < LOOK or not (KZ0 - 1 <= mins[j] < KZ1 - 1):
                continue
            A = atr[j]
            if not np.isfinite(A) or A <= 0:
                continue
            a = j - LOOK
            iX = a + int(np.argmax(h[a:j + 1]))
            if iX == j or iX <= a:
                continue
            iO = a + int(np.argmin(l[a:iX + 1]))
            if iO == iX or (iO, iX) in seen:
                continue
            X, O = h[iX], l[iO]
            s = X - O
            if s < 2 * A:
                continue
            e = X - 0.618 * s
            if l[iX + 1:j + 1].min() <= e:
                continue
            f = j + 1
            if h[f] > X or not (l[f] < e):
                continue
            tol = 0.15 * A
            tfs = sorted({z[1] for z in m19.active(P19, j, t[j], e - tol, e + tol)})
            if not tfs:
                continue
            seen.add((iO, iX))
            row = dict(sym=sym, side=W["side"], t=int(t[f]), day=d, conf=len(tfs), tfs=",".join(tfs), minute=int(mins[f]),
                       legA=s / A, tr4h=m21.trend_at(P20["H"]["4h"], f), tr1h=m21.trend_at(P20["H"]["1h"], f))
            tg = m21.targets(W, P, f, e, X, d)
            for sname, stop in (("79", X - 0.79 * s - 0.1 * A), ("low", O - 0.1 * A)):
                R = e - stop
                mfe, stopped, endR = m25.path(h, l, c, mins, f, e, stop, N)
                row.update({f"R_{sname}": R, f"c1_{sname}": 1e-4 * abs(e) / R, f"mfe_{sname}": mfe, f"stopped_{sname}": stopped,
                            f"endR_{sname}": endR, f"XR_{sname}": (X - e) / R, f"liqR_{sname}": ((tg[0] - e) / R) if tg else np.nan})
            out.append(row)
    return out


def rows():
    p = ROOT / "data-cache" / "ote26_rows.pkl"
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


view = m25.view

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
            print(f"\n== 1m · limit 0.618 + ≥1 confluence · {label} · {bname} · {len(v[v.sym == 'NQ']) / wk:.1f} trades/wk on NQ")
            print(f"  {'':<14}{'n':>5}" + "".join(f"{names[x]:>15}" for x in TG) + f"{'median stop':>15}")
            for pn, mk in per(v).items():
                q = v[mk]
                print(f"  {pn:<14}{len(q):>5}" + "".join(f"{m22.cell(m22.daystat(q, m22.outcome(q, x))):>15}" for x in TG) + f"{q.R.median():>13.1f} pt")
    print("\n== Summary (stop under 0.79, 4H trend), 0.5% risk per trade")
    v = view(df[df.tr4h], "79")
    for tg, nm in (("2", "2R"), ("liq", "liq.≥2R")):
        for sym in ("NQ", "ES", "NQ+ES"):
            q = (v if sym == "NQ+ES" else v[v.sym == sym]).sort_values("t")
            r = m22.outcome(q, tg); eq = np.cumsum(r) * 0.5
            yrs = pd.to_datetime(q.t, unit="ms").dt.year.to_numpy()
            by = " ".join(f"{y}:{r[yrs == y].mean():+.2f}R/{r[yrs == y].sum() * 0.5:+.0f}%" for y in sorted(set(yrs)))
            s = np.sort(r)
            print(f"  target {nm:<9} {sym:<6} {len(q) / wk:.1f}/wk n={len(q)} {m22.cell(m22.daystat(q, r))} win {np.mean(r > 0):.0%} "
                  f"account {eq[-1]:+.1f}% drawdown {(eq - np.maximum.accumulate(np.maximum(eq, 0))).min():.1f}% "
                  f"without the top 5 {s[:-5].mean():+.2f}R | {by}")
