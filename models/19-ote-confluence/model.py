"""
19 · OTE with stacked CE confluence (model from the 393ticks video "Precise Top & Bottom Tick Entry Model").
Run:  python models/19-ote-confluence/model.py [duka|yahoo|perp]

Rules (from the video, translated into unambiguous code; long — short mirrored):
    1. H4 bias — as in model 18: A = trend AND (discount OR reaction from an HTF level), variants B / C / trend / none.
    2. Wave on 5m: extreme X over the last 4 hours (48 candles) and the lowest low O before it (internal or external
       low → external high). Wave ≥ 3 ATR(5m), at least one opposite candle after the high (the pullback has started).
    3. Fibonacci: 0.5 — "attention zone" only; entry levels — 0.62, 0.705, 0.79.
    4. Confluences — midpoints (CE) of untested PD arrays on 5m, 15m, 1H, 4H:
           FVG (gap midpoint), OB (midpoint of the last bearish candle before a close above its high),
           RB / wick (midpoint of a lower wick ≥ 50% of the candle).
       A CE matches a Fibonacci level if it is within 0.1 ATR(5m) ("a couple of ticks").
       Liquidity (an untaken 15m swing low between the entry and price — "engineered liquidity") adds +1.
       At least 3 confluences are required: the Fibonacci level + 2 from the list. The level closest to price with 3 is used,
       and the limit goes on the highest CE in the cluster ("take the top level, just get in").
    5. Entry: in Asia (20:00–24:00) and London (2:00–5:00) — a limit; in NY AM (9:30–11:00) — conservative:
       touch of the level → entry at the close of a bullish 5m candle above the previous high (within 6 candles of the touch).
    6. Stop: beyond the wave low O (−0.1 ATR); if that is farther than 3 ATR — 0.1 ATR below 0.79.
    7. Target: the nearest liquidity above that is ≥ 5R away: wave high, PDH, Asia / London highs, untaken
       15m swing highs. None — no trade.
    8. Break-even: after the internal high breaks (highest of the 6 5m candles before the entry).
    9. Day rules: one position, ≤ 2 losses per CME trading day, stop after a winner.
       Time exit — 15:55 NY (a trade from Asia is held until 15:55 the next day).
Honesty: a limit fills only if price traded through it; in the fill minute the stop is checked, the target is not;
stop and target in the same minute = stop; levels, zones, swings — closed candles only.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view as _sw  # noqa: E402

from qm.ict import atr14  # noqa: E402
from qm.intraday import Lcg  # noqa: E402
from qm.setups import fmt, stat  # noqa: E402

_spec = importlib.util.spec_from_file_location("m18_for_19", ROOT / "models/18-ict-ote/model.py")
m18 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m18)


def fast_pivots(h, l, n=2):
    """The same n-n fractals as in model 18, but vectorised (fast on millions of minutes)."""
    N = len(h)
    ph, pl = np.zeros(N, bool), np.zeros(N, bool)
    if N >= 2 * n + 1:
        Wh, Wl = _sw(h, 2 * n + 1), _sw(l, 2 * n + 1)
        ph[n:N - n] = (Wh[:, n] > Wh[:, :n].max(1)) & (Wh[:, n] >= Wh[:, n + 1:].max(1))
        pl[n:N - n] = (Wl[:, n] < Wl[:, :n].min(1)) & (Wl[:, n] <= Wl[:, n + 1:].min(1))
    return ph, pl


m18.pivots = fast_pivots

KZ = {"asia": (1200, 1440), "london": (120, 300), "ny": (570, 660)}
TF = {"5m": (5, 2 * 1440), "15m": (15, 5 * 1440), "1h": (60, 10 * 1440), "4h": (240, 30 * 1440)}   # minutes per candle, zone life
INF = 1 << 60
P0 = dict(kz=("asia", "london", "ny"), mode="mix", levels=(0.62, 0.705, 0.79), tol=0.10, min_conf=3, legBars=48, legATR=3.0,
          buf=0.10, maxStopATR=3.0, minR_ATR=0.5, minRR=5.0, wait=48, trigBars=6, ihBars=6)


def kz_of(m, kzs):
    for k in kzs:
        a, b = KZ[k]
        if a <= m < b:
            return k
    return None


# ---------------------------------------------------------------------------------------------- the "world" setup
def world(D, side):
    """Long world: for shorts prices are mirrored (high ↔ −low), and all code is written for longs only."""
    W = {k: v for k, v in D.items() if not k.startswith("_")}
    if side < 0:
        W.update(o=-D["o"], h=-D["l"], l=-D["h"], c=-D["c"])
    W["side"] = side
    return W


def prepare(W):
    if "_19" in W:
        return W["_19"]
    P18 = m18.prepare(W)                                    # H4 trend, dealing range, H4 FVG, 15m swings
    h1, l1, mins = W["h"], W["l"], W["min"]
    # --- PD arrays per timeframe: creation minute, CE, first CE touch (minute), expiry (ms)
    Z = {}
    for name, (n_, life) in TF.items():
        B = m18.bars(W, n_)
        o, h, l, c, last = B["o"], B["h"], B["l"], B["c"], B["last"]
        maxb = life // n_
        z = [(k, (h[k - 2] + l[k]) / 2, 0) for k in np.flatnonzero(l[2:] > h[:-2]) + 2]
        z += [(k + 1, (h[k] + l[k]) / 2, 1) for k in np.flatnonzero((c[:-1] < o[:-1]) & (c[1:] > h[:-1]))]
        bl, rg = np.minimum(o, c), h - l
        z += [(k, (l[k] + bl[k]) / 2, 2) for k in np.flatnonzero((rg > 0) & (bl - l >= 0.5 * rg))]
        z.sort()
        cr, ce, mm, ex, kd = [], [], [], [], []
        for k, x, kind in z:
            hit = np.flatnonzero(l[k + 1:k + 1 + maxb] <= x)
            if len(hit):
                kb = k + 1 + hit[0]
                a = last[kb - 1] + 1
                first = a + int(np.argmax(l1[a:last[kb] + 1] <= x))     # exact minute of the first CE touch
            else:
                first = INF
            cr.append(last[k]); ce.append(x); mm.append(first); ex.append(W["t"][last[k]] + life * 60_000); kd.append(kind)
        Z[name] = dict(cr=np.array(cr), ce=np.array(ce), mm=np.array(mm), ex=np.array(ex), kd=np.array(kd))
    # --- 5m candles and ATR
    B5 = m18.bars(W, 5)
    atr5 = np.array([np.nan if x is None else x for x in atr14(B5["h"], B5["l"], B5["c"])])
    # --- CME trading day (18:00 → 17:00) and its levels
    loc = pd.to_datetime(pd.Series(W["t"]), unit="ms", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    dk = ((loc + pd.Timedelta(hours=6)) - pd.Timestamp("1970-01-01")).dt.days.to_numpy()
    df = pd.DataFrame(dict(dk=dk, h=h1, l=l1, m=mins))
    day_hi, day_lo = df.groupby("dk").h.max(), df.groupby("dk").l.min()
    asia_hi = df[df.m >= 1200].groupby("dk").h.max()
    lon_hi = df[(df.m >= 120) & (df.m < 300)].groupby("dk").h.max()
    days = day_hi.index.to_numpy()
    prev = {d: days[i - 1] for i, d in enumerate(days) if i > 0}
    P = dict(P18=P18, Z=Z, B5=B5, atr5=atr5, dk=dk, prev=prev, day_hi=day_hi.to_dict(), day_lo=day_lo.to_dict(),
             asia_hi=asia_hi.to_dict(), lon_hi=lon_hi.to_dict(),
             sw_lo=P18["sw15_lo"], sw_lo_i=np.array([i for i, _ in P18["sw15_lo"]]),
             sw_hi=P18["sw15_hi"], sw_hi_i=np.array([i for i, _ in P18["sw15_hi"]]))
    W["_19"] = P
    return P


def active(P, now, t_now, lo, hi):
    """CE of every live (untouched) zone inside the price band [lo, hi] at minute now: list of (price, TF, kind)."""
    out = []
    for name, (n_, life) in TF.items():
        z = P["Z"][name]
        a, b = np.searchsorted(z["cr"], [now - 2 * life, now + 1])
        if a >= b:
            continue
        ce, mm, ex = z["ce"][a:b], z["mm"][a:b], z["ex"][a:b]
        sel = np.flatnonzero((ce >= lo) & (ce <= hi) & (mm > now) & (ex > t_now))
        out += [(ce[k], name, ("FVG", "OB", "RB")[z["kd"][a + k]]) for k in sel]
    return out


def untaken(W, pts, idx, now, lo, hi, below, horizon=3 * 1440):
    """Untaken 15m swings (confirmed before now) with a price in (lo, hi)."""
    a, b = np.searchsorted(idx, [now - horizon, now])
    out = []
    for ci, x in pts[a:b]:
        if lo < x < hi:
            seg = W["l"][ci + 1:now + 1] if below else W["h"][ci + 1:now + 1]
            if not len(seg) or (seg.min() > x if below else seg.max() < x):
                out.append(x)
    return out


# ---------------------------------------------------------------------------------------------- setup search
def setup(W, P, j, p, used):
    B5, A5 = P["B5"], P["atr5"][j]
    if not np.isfinite(A5) or A5 <= 0:
        return None
    o, h, l, c = B5["o"], B5["h"], B5["l"], B5["c"]
    a = max(0, j - p["legBars"])
    iX = a + int(np.argmax(h[a:j + 1]))
    if iX <= a or iX == j:
        return None
    iO = a + int(np.argmin(l[a:iX + 1]))
    if iO == iX:
        return None
    X, O = h[iX], l[iO]
    size = X - O
    q = slice(iX + 1, j + 1)
    if size < p["legATR"] * A5 or not (c[q] < o[q]).any():
        return None
    key = (iX, iO)
    if key in used:
        return None
    pb = l[q].min()                                           # deepest pullback point so far
    lvl = lambda f: X - f * size
    tol = p["tol"] * A5
    if pb < lvl(0.79) - tol:
        used.add(key); return None                            # the pullback already went through the whole OTE
    now = B5["last"][j]
    t_now = W["t"][now]
    zs = active(P, now, t_now, lvl(0.79) - tol, min(lvl(0.5), pb))
    best = None
    for f in sorted(p["levels"]):                             # from the level closest to price to the farthest
        L_ = lvl(f)
        if L_ >= pb:
            continue                                          # price already went through this level
        mem = [z for z in zs if abs(z[0] - L_) <= tol and z[0] < pb]
        lim = max([L_] + [z[0] for z in mem])
        liq = untaken(W, P["sw_lo"], P["sw_lo_i"], now, lim, pb, below=True)
        conf = 1 + len(mem) + (1 if liq else 0)
        if conf >= p["min_conf"]:
            best = dict(f=f, lim=lim, conf=conf, kinds=[f"{z[2]} {z[1]}" for z in mem] + (["liquidity"] if liq else []))
            break
    if best is None:
        return None
    used.add(key)
    lim = best["lim"]
    pivot = O - p["buf"] * A5
    stop = pivot if lim - pivot <= p["maxStopATR"] * A5 else lvl(0.79) - p["buf"] * A5
    if lim - stop < p["minR_ATR"] * A5:
        stop = pivot
    R = lim - stop
    if not R >= p["minR_ATR"] * A5:
        return None
    # --- target: the nearest liquidity above that is ≥ minRR away
    d = P["dk"][now]
    m = W["min"][now]
    tg = [X]
    pv = P["prev"].get(d)
    if pv is not None:
        tg.append(P["day_hi"][pv])
    if not (1200 <= m) and d in P["asia_hi"]:
        tg.append(P["asia_hi"][d])                            # Asia of this CME day is already over
    if m >= 300 and m < 1200 and d in P["lon_hi"]:
        tg.append(P["lon_hi"][d])
    tg += untaken(W, P["sw_hi"], P["sw_hi_i"], now, lim, np.inf, below=False)
    need = lim + p["minRR"] * R
    tg = [x for x in tg if x >= need]
    if not tg:
        return None
    k_bias = m18.bias_at(W, P["P18"], 1, now, O, P["day_lo"][pv] if pv is not None else -np.inf, P["P18"]["fvg_bull"], P["P18"]["H4"])
    return dict(best, stop=stop, tgt=min(tg), X=X, O=O, R=R, j0=j, placed=now, atr=A5, bias=k_bias)


def scan(W, p):
    """All trade candidates of one world (one side) across the whole history."""
    P = prepare(W)
    B5, last5 = P["B5"], P["B5"]["last"]
    h1, l1, mins = W["h"], W["l"], W["min"]
    used, out, od = set(), [], None
    for j in range(60, len(last5)):
        a1, b1 = last5[j - 1] + 1, last5[j] + 1
        # --- 1) live order: minutes of this 5m candle
        if od is not None:
            for k in range(a1, b1):
                kz = kz_of(mins[k], p["kz"])
                if kz is None or h1[k] > od["X"]:
                    od = None; break                             # end of the kill zone or a new wave high (the grid moves)
                if od["mode"] == "limit":
                    if l1[k] < od["lim"]:
                        out.append(dict(od, fill=k, entry=od["lim"], kz=kz)); od = None; break
                else:
                    if od.get("touch") is not None and l1[k] <= od["stop"]:
                        od = None; break
                    if od.get("touch") is None and l1[k] <= od["lim"]:
                        od["touch"] = j
            if od is not None and od["mode"] == "trigger" and od.get("touch") is not None:
                o5, h5, c5 = B5["o"], B5["h"], B5["c"]
                if j - od["touch"] > p["trigBars"]:
                    od = None
                elif c5[j] > o5[j] and c5[j] > h5[j - 1] and c5[j] - od["stop"] >= p["minR_ATR"] * od["atr"] and \
                        od["tgt"] - c5[j] >= p["minRR"] * (c5[j] - od["stop"]):
                    out.append(dict(od, fill=last5[j], entry=c5[j], kz=kz_of(mins[last5[j]], p["kz"]) or "ny", trig_fill=True)); od = None
            if od is not None and j - od["j0"] >= p["wait"]:
                od = None
        # --- 2) new setup at the candle close
        if od is None:
            nxt = last5[j] + 1
            if nxt >= len(mins):
                break
            kz = kz_of(mins[nxt], p["kz"])
            if kz is None:
                continue
            s = setup(W, P, j, p, used)
            if s is not None:
                s["mode"] = ("trigger" if kz == "ny" else "limit") if p["mode"] == "mix" else p["mode"]
                od = s
    return out


# ---------------------------------------------------------------------------------------------- trade execution
def walk(W, c, be=True):
    """A trade in the long world from the fill minute. Result in R before costs."""
    h, l, cl, mins = W["h"], W["l"], W["c"], W["min"]
    e, s, tg, f = c["entry"], c["stop"], c["tgt"], c["fill"]
    R = e - c["stop"]
    ih = c.get("ih") if be else None
    k = f if not c.get("trig_fill") else f + 1                  # entry at a minute close — from the next one
    while k < len(cl):
        if l[k] <= s:
            return (s - e) / R, k
        if k > f and h[k] >= tg:
            return (tg - e) / R, k
        if k > f and 955 <= mins[k] < 1200:
            return (cl[k] - e) / R, k
        if ih is not None and k > f and h[k] > ih:
            s = max(s, e)
        k += 1
    return (cl[-1] - e) / R, len(cl) - 1


def candidates(data, p):
    key = tuple(sorted((k, str(v)) for k, v in p.items()))
    out = []
    for sym, D in data.items():
        cache = D.setdefault("_scan19", {})
        if key not in cache:
            res = []
            for side in (1, -1):
                W = D.setdefault("_w19", {}).get(side) or D["_w19"].setdefault(side, world(D, side))
                P = prepare(W)
                for c in scan(W, p):
                    kc = P["B5"]["closed"][c["fill"]] if not c.get("trig_fill") else P["B5"]["closed"][c["fill"]] + 1
                    kc = max(kc, 0)
                    ih = P["B5"]["h"][max(0, kc - p["ihBars"] + 1):kc + 1].max() if kc >= 0 else None
                    c["ih"] = ih if ih is not None and c["entry"] < ih < c["tgt"] else None
                    c["side"], c["sym"], c["day"] = side, sym, P["dk"][c["fill"]]
                    res.append(c)
            cache[key] = res
        out += cache[key]
    return out


def run(data, bias="A", be=True, max_loss=2, stop_after_win=True, **kw):
    p = {**P0, **kw}
    cands = [c for c in candidates(data, p) if m18.BIAS[bias](c["bias"])]
    cands.sort(key=lambda c: (c["sym"], c["day"], c["fill"]))
    trades, cur = [], None
    for c in cands:
        g = (c["sym"], c["day"])
        if g != cur:
            cur, busy, losses, won = g, -1, 0, False
        if c["fill"] <= busy or won or losses >= max_loss:
            continue
        W = data[c["sym"]]["_w19"][c["side"]]
        res, k = walk(W, c, be)
        e = abs(c["entry"])
        trades.append(dict(sym=c["sym"], t=int(W["t"][c["fill"]]), i=c["fill"], dir=c["side"], gross=res, c1=1e-4 * e / c["R"],
                           R=c["R"], T=(c["tgt"] - c["entry"]) / c["R"], kz=c["kz"], conf=c["conf"], f=c["f"], kinds=c["kinds"],
                           mode="trigger" if c.get("trig_fill") else "limit", _c=c))
        busy = k
        if res > 0:
            won = stop_after_win
        elif res < 0:
            losses += 1
    return sorted(trades, key=lambda x: x["t"])


def net(trades, bp):
    return [x["gross"] - bp * x["c1"] for x in trades]


def random_direction(data, trades, bp, runs=200, seed=2024):
    """Same entry time and price, same stop and target in R, no break-even; coin-flip direction."""
    rnd = Lcg(seed)
    out = []
    for _ in range(runs):
        tot = 0.0
        for x in trades:
            c = x["_c"]
            flip = rnd() < 0.5
            W = data[x["sym"]]["_w19"][-c["side"] if flip else c["side"]]
            e = -c["entry"] if flip else c["entry"]
            cc = dict(entry=e, stop=e - c["R"], tgt=e + x["T"] * c["R"], fill=c["fill"], trig_fill=c.get("trig_fill"))
            r, _ = walk(W, cc, be=False)
            tot += r - bp * x["c1"]
        out.append(tot / len(trades))
    return sorted(out)


def load_data(src="duka"):
    return m18.load_data(src)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "duka"
    data = load_data(src)
    print(f"Data: {src}, " + ", ".join(f"{k} {D['date'][0]}…{D['date'][-1]}" for k, D in data.items()), flush=True)
    tr = run(data)
    print(f"== 19 · OTE + 3 CE confluences (bias A, mix: limit Asia/London, trigger NY)  — {len(tr)} trades")
    for bp in (0.0, 0.25, 0.4):
        print(f"  costs {bp:.2f} bp: {fmt(stat(net(tr, bp)))}")
    if tr:
        print(f"  1 bp in R: median {np.median([x['c1'] for x in tr]):.2f}R;  mean target {np.mean([x['T'] for x in tr]):.1f}R;  "
              f"median stop {np.median([x['R'] for x in tr]):.1f} points")
        nobe = run(data, be=False)
        a = stat(net(nobe, 0.25))
        rnd = random_direction(data, nobe, 0.25)
        print(f"  no break-even (0.25 bp): {fmt(a)}")
        print(f"  random direction (no BE, 0.25 bp): median {rnd[len(rnd) // 2]:+.2f}R, 95% {rnd[int(len(rnd) * .95)]:+.2f}R"
              f" → random is no worse in {sum(x >= a['avgR'] for x in rnd) / len(rnd):.0%}" if a else "")
        for x in tr:
            x["year"] = str(pd.Timestamp(x["t"], unit="ms").year)
        for key, vals in (("kz", ("asia", "london", "ny")), ("mode", ("limit", "trigger")), ("f", (0.62, 0.705, 0.79)),
                          ("conf", (3, 4, 5)), ("sym", tuple(data)), ("year", tuple(sorted({x["year"] for x in tr})))):
            for v in vals:
                print(f"    {key}={v!s:<8} {fmt(stat(net([x for x in tr if x[key] == v], 0.25)))}")
    print("== Variants (0.25 bp)", flush=True)
    for name, kw in [("bias B", dict(bias="B")), ("bias C", dict(bias="C")), ("H4 trend only", dict(bias="trend")),
                     ("no bias (control)", dict(bias="none")),
                     ("all entries by limit", dict(mode="limit")), ("all entries by trigger", dict(mode="trigger")),
                     ("confluences ≥ 2", dict(min_conf=2)), ("confluences ≥ 4", dict(min_conf=4)),
                     ("tolerance 0.05 ATR", dict(tol=0.05)), ("tolerance 0.2 ATR", dict(tol=0.2)),
                     ("target ≥ 3R", dict(minRR=3.0)), ("target ≥ 2R", dict(minRR=2.0)),
                     ("no daily trade limit", dict(max_loss=99, stop_after_win=False))]:
        print(f"  {name:<28} {fmt(stat(net(run(data, **kw), 0.25)))}", flush=True)
