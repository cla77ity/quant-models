"""
20 · ICT OTE NY AM — refined rules.   Run:  python models/20-ict-ote-ny/model.py

Rules (long; short mirrored, the same code on flipped prices):
    1. Bias — 1H or 4H structure (both tested): the last structure break is up (close above a swing high, 2-2 fractals).
       Plus "where the trend continues from": the wave low in the discount of the HTF dealing range (below 50%) OR inside a 1H/4H PD array
       (FVG / OB / RB not yet broken down before the wave).
    2. Wave on 1m or 5m (both tested): a liquidity sweep (PDL, Asia low, London low, an untaken 15m swing low) or,
       in the "no sweep" variant, a fresh local low → MSS (close above the last swing high before the low) → high after the MSS.
    3. OTE: only the 0.618–0.79 retracement of the wave.
    4. Triggers — OB only (the last bearish candle before the break, zone high…low) and RB (the low candle with a lower wick ≥ 50%,
       zone body bottom…low). Limit at the PROXIMAL edge (start of the level), stop beyond the DISTAL edge.
       The proximal edge must be inside OTE and untested. The one closest to price is used.
    5. Confluence: inside the trigger zone (with a 25% margin of its width) lies the CE of an untouched higher-timeframe PD array
       (for 1m — 5m/15m/1H/4H, for 5m — 15m/1H/4H).
    6. Target — the nearest liquidity with the trend whose RR falls in the band (2–3R, 5–10R or 10–20R):
       wave high, Asia and London highs, PDH, untaken 15m and 1H swing highs. None — no trade.
    7. NY AM only: limits live 9:30–11:00 (the sweep may start at 9:00). Exit — stop, target or 15:55.
    8. Day: one position, at most 3 losses, after the first winner the day is over. 0.5% risk per trade.
Honesty: a limit fills only if price traded through it, and only after the candle on which it was placed;
the stop is checked in the fill minute, the target is not; stop and target in the same minute = stop; everything on closed candles.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm.setups import fmt, stat  # noqa: E402

_spec = importlib.util.spec_from_file_location("m19_for_20", ROOT / "models/19-ote-confluence/model.py")
m19 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m19)
m18 = m19.m18
fast_pivots = m19.fast_pivots

KZ0, KZ1, PRE = 570, 660, 30            # 9:30–11:00 NY, sweep from 9:00
INF = m19.INF
BUCKETS = {"2-3R": (2.0, 3.0), "5-10R": (5.0, 10.0), "10-20R": (10.0, 20.0)}


# ---------------------------------------------------------------------------------------------- higher timeframe
def htf(W, minutes, life_days=30):
    """Trend, dealing range, PD arrays (bottom/top, first minute of a downside break) and swing highs of the timeframe."""
    B = m18.bars(W, minutes)
    o, h, l, c, last = B["o"], B["h"], B["l"], B["c"], B["last"]
    hp, lp = fast_pivots(h, l)
    n = len(c)
    tr, lo, hi = np.zeros(n), np.full(n, np.nan), np.full(n, np.nan)
    sh = sl = None
    t = 0
    for k in range(n):
        if k >= 2 and hp[k - 2]: sh = h[k - 2]
        if k >= 2 and lp[k - 2]: sl = l[k - 2]
        if sh is not None and c[k] > sh: t = 1
        if sl is not None and c[k] < sl: t = -1
        tr[k] = t
        if sh is not None and sl is not None:
            lo[k], hi[k] = sl, sh
    z = [(k, h[k - 2], l[k]) for k in np.flatnonzero(l[2:] > h[:-2]) + 2]
    z += [(k + 1, l[k], h[k]) for k in np.flatnonzero((c[:-1] < o[:-1]) & (c[1:] > h[:-1]))]
    bl, rg = np.minimum(o, c), h - l
    z += [(k, l[k], bl[k]) for k in np.flatnonzero((rg > 0) & (bl - l >= 0.5 * rg))]
    z.sort()
    maxb = life_days * 1440 // minutes
    cr, bot, top, fb = [], [], [], []
    for k, b_, t_ in z:
        hit = np.flatnonzero(l[k + 1:k + 1 + maxb] < b_)
        if len(hit):
            kb = k + 1 + hit[0]
            a = last[kb - 1] + 1
            first = a + int(np.argmax(W["l"][a:last[kb] + 1] < b_))
        else:
            first = INF
        cr.append(last[k]); bot.append(b_); top.append(t_); fb.append(first)
    sw = [(last[k + 2], h[k]) for k in range(n - 2) if hp[k]]
    return dict(B=B, trend=tr, eq_lo=lo, eq_hi=hi, cr=np.array(cr), bot=np.array(bot), top=np.array(top), fb=np.array(fb),
                sw=sw, sw_i=np.array([i for i, _ in sw]), life=life_days * 1440)


def prepare(W):
    if "_20" in W:
        return W["_20"]
    P19 = m19.prepare(W)
    dk, mins = P19["dk"], W["min"]
    df = pd.DataFrame(dict(dk=dk, l=W["l"], m=mins))
    asia_lo = df[df.m >= 1200].groupby("dk").l.min().to_dict()
    lon_lo = df[(df.m >= 120) & (df.m < 300)].groupby("dk").l.min().to_dict()
    H = {"1h": htf(W, 60), "4h": htf(W, 240)}
    E = {}
    N = len(W["c"])
    for name, n_ in (("1m", 1), ("5m", 5)):
        B = dict(o=W["o"], h=W["h"], l=W["l"], c=W["c"], last=np.arange(N)) if n_ == 1 else P19["B5"]
        ph, _ = fast_pivots(B["h"], B["l"])
        endm = mins[B["last"]]
        sel = np.flatnonzero((endm >= KZ0 - PRE) & (endm < KZ1))
        days = {}
        for e in sel:
            days.setdefault(dk[B["last"][e]], []).append(e)
        E[name] = dict(B=B, ph=np.flatnonzero(ph), days=days, n=n_)
    P = dict(P19=P19, asia_lo=asia_lo, lon_lo=lon_lo, H=H, E=E)
    W["_20"] = P
    return P


def bias_of(W, P, tf, minute, L, iL_min):
    """HTF bias in the long world at a minute: trend, discount (wave low below 50% of the range), level (wave low inside a PD array)."""
    Hd = P["H"][tf]
    k = Hd["B"]["closed"][minute]
    if k < 3:
        return dict(trend=False, disc=False, lvl=False)
    tr = Hd["trend"][k] > 0
    lo, hi = Hd["eq_lo"][k], Hd["eq_hi"][k]
    disc = bool(np.isfinite(lo) and L < (lo + hi) / 2)
    lvl = False
    for t2 in (["1h", "4h"] if tf == "1h" else ["4h"]):
        Z = P["H"][t2]
        a, b = np.searchsorted(Z["cr"], [iL_min - Z["life"], iL_min])
        if a < b:
            bot, top, fb = Z["bot"][a:b], Z["top"][a:b], Z["fb"][a:b]
            ok = (L <= top) & (L >= bot - 0.5 * (top - bot)) & (fb >= iL_min - PRE)
            if ok.any():
                lvl = True; break
    return dict(trend=bool(tr), disc=disc, lvl=lvl)


# ---------------------------------------------------------------------------------------------- one day
def scan_day(W, P, et, d, p):
    Ed = P["E"][et]
    B, ph = Ed["B"], Ed["ph"]
    eidx = Ed["days"].get(d)
    if not eidx or len(eidx) < 10:
        return []
    o, h, l, c, last = B["o"], B["h"], B["l"], B["c"], B["last"]
    P19 = P["P19"]
    mins, L1 = W["min"], W["l"]
    mss_bars = 60 // Ed["n"]
    start_min = last[eidx[0] - 1] + 1 if eidx[0] > 0 else 0
    pv = P19["prev"].get(d)
    pools = []
    if pv is not None: pools.append(["PDL", P19["day_lo"][pv], 0])
    if d in P["asia_lo"]: pools.append(["Asia", P["asia_lo"][d], 0])
    if d in P["lon_lo"]: pools.append(["London", P["lon_lo"][d], 0])
    a, b = np.searchsorted(P19["sw_lo_i"], [start_min - 1440, last[eidx[-1]]])
    pools += [["15m", x, ci + 1] for ci, x in P19["sw_lo"][a:b]]
    live = []
    for pl in pools:
        s0 = max(pl[2], start_min - 1440)
        if s0 < start_min and L1[s0:start_min].min() < pl[1]:
            continue                                         # already swept before the window
        live.append(pl)
    out, st = [], None
    for e in eidx:
        m_end = mins[last[e]]
        swept = None
        for pl in live:
            if pl[2] <= last[e] and l[e] < pl[1]:
                swept = swept or pl[0]
                pl[2] = INF
        if st is not None and l[e] < st["L"]:
            if swept is None and st["mss"] is None and st["sweep"] != "none":
                swept = st["sweep"]
            st = None
        if swept is not None and st is None:
            st = dict(L=l[e], iL=e, sweep=swept, mss=None, H=None, order=None)
        if st is None and not p["sweep"] and m_end >= KZ0 - 1:
            lo_i = max(eidx[0], e - 30)
            k_ = lo_i + int(np.argmin(l[lo_i:e + 1]))
            if k_ < e:
                st = dict(L=l[k_], iL=k_, sweep="none", mss=None, H=None, order=None)
        if st is None:
            continue
        if st["mss"] is None:
            if e - st["iL"] > mss_bars:
                st = None; continue
            k = np.searchsorted(ph, st["iL"]) - 1
            while k >= 0 and ph[k] + 2 > e:
                k -= 1
            if k < 0 or ph[k] < eidx[0] - 4 * mss_bars:
                continue
            if c[e] > h[ph[k]]:
                st["mss"] = e
                iH = st["iL"] + int(np.argmax(h[st["iL"]:e + 1]))
                st["H"] = h[iH]
            else:
                continue
        od = st["order"]
        if od is not None and e > od["placed"]:
            if h[e] <= st["H"]:
                a1 = last[e - 1] + 1 if e > 0 else 0
                seg = np.flatnonzero((L1[a1:last[e] + 1] < od["lim"]) & (mins[a1:last[e] + 1] >= KZ0) & (mins[a1:last[e] + 1] < KZ1))
                if len(seg):
                    f = a1 + int(seg[0])
                    out.append(dict(od, fill=f, entry=od["lim"], L=st["L"], iL_min=last[st["iL"]], H=st["H"], sweep=st["sweep"]))
                    st = None
                    continue
        if h[e] > st["H"]:
            st["H"] = h[e]
        L, H = st["L"], st["H"]
        rng = H - L
        if rng <= 0:
            continue
        z_hi, z_lo = H - p["ote"][0] * rng, H - p["ote"][1] * rng
        cand = []
        if "ob" in p["trig"]:
            for k in range(st["mss"], max(st["iL"] - 5, eidx[0]) - 1, -1):
                if c[k] < o[k]:
                    cand.append(("OB", h[k], l[k])); break
        if "rb" in p["trig"]:
            k = st["iL"]
            bl = min(o[k], c[k])
            if h[k] - l[k] > 0 and bl - l[k] >= 0.5 * (h[k] - l[k]):
                cand.append(("RB", bl, l[k]))
        now = last[e]
        best = None
        for kind, prox, far in cand:
            if not (z_lo <= prox <= z_hi) or far >= prox:
                continue
            if st["mss"] + 1 <= e and l[st["mss"] + 1:e + 1].min() <= prox:
                continue
            if prox - far < p["minR_bp"] * 1e-4 * abs(prox):
                continue
            if p["conf"]:
                w = 0.25 * (prox - far)
                zs = [z for z in m19.active(P19, now, W["t"][now], far - w, prox + w) if not (et == "5m" and z[1] == "5m")]
                if not zs:
                    continue
                conf = sorted({f"{z[2]} {z[1]}" for z in zs})
            else:
                conf = []
            if best is None or prox > best[1]:
                best = (kind, prox, far, conf)
        if best is None or not (KZ0 - Ed["n"] <= m_end < KZ1 - 1):
            st["order"] = None
        else:
            st["order"] = dict(kind=best[0], lim=best[1], stop=best[2], conf=best[3], placed=e)
    return out


def finish(W, P, c, d):
    """After the fill: 1H and 4H bias, list of targets (liquidity above the entry)."""
    P19 = P["P19"]
    f = c["fill"]
    c["b1h"] = bias_of(W, P, "1h", f, c["L"], c["iL_min"])
    c["b4h"] = bias_of(W, P, "4h", f, c["L"], c["iL_min"])
    tg = [c["H"]]
    pv = P19["prev"].get(d)
    if pv is not None: tg.append(P19["day_hi"][pv])
    if d in P19["asia_hi"]: tg.append(P19["asia_hi"][d])
    if d in P19["lon_hi"]: tg.append(P19["lon_hi"][d])
    tg += m19.untaken(W, P19["sw_hi"], P19["sw_hi_i"], f, c["entry"], np.inf, below=False)
    Hh = P["H"]["1h"]
    tg += m19.untaken(W, Hh["sw"], Hh["sw_i"], f, c["entry"], np.inf, below=False, horizon=10 * 1440)
    c["R"] = c["entry"] - c["stop"]
    c["targets"] = sorted({x for x in tg if x > c["entry"]})
    c["day"] = d
    return c


def candidates(data, et, p):
    key = (et, p["sweep"], tuple(p["trig"]), p["conf"], tuple(p["ote"]), p["minR_bp"])
    out = []
    for sym, D in data.items():
        cache = D.setdefault("_scan20", {})
        if key not in cache:
            res = []
            for side in (1, -1):
                ws = D.setdefault("_w19", {})
                W = ws.get(side) or ws.setdefault(side, m19.world(D, side))
                P = prepare(W)
                for d in sorted(P["E"][et]["days"]):
                    for c in scan_day(W, P, et, d, p):
                        c.update(side=side, sym=sym)
                        res.append(finish(W, P, c, d))
            cache[key] = res
        out += cache[key]
    return out


BIAS = {"A": lambda b: b["trend"] and (b["disc"] or b["lvl"]), "trend": lambda b: b["trend"], "none": lambda b: True}


def run(data, et="1m", sweep=True, trig=("ob", "rb"), conf=True, bias_tf="4h", bias="A", rr="5-10R",
        max_loss=3, stop_after_win=True, ote=(0.618, 0.79), minR_bp=1.0):
    p = dict(sweep=sweep, trig=tuple(trig), conf=conf, ote=tuple(ote), minR_bp=minR_bp)
    lo, hi = BUCKETS[rr]
    cs = []
    for c in candidates(data, et, p):
        if not BIAS[bias](c["b1h" if bias_tf == "1h" else "b4h"]):
            continue
        tg = [x for x in c["targets"] if lo <= (x - c["entry"]) / c["R"] <= hi]
        if not tg:
            continue
        cs.append(dict(c, tgt=min(tg)))
    cs.sort(key=lambda c: (c["sym"], c["day"], c["fill"]))
    trades, cur = [], None
    for c in cs:
        g = (c["sym"], c["day"])
        if g != cur:
            cur, busy, losses, won = g, -1, 0, False
        if c["fill"] <= busy or won or losses >= max_loss:
            continue
        W = data[c["sym"]]["_w19"][c["side"]]
        res, k = m19.walk(W, c, be=False)
        trades.append(dict(sym=c["sym"], t=int(W["t"][c["fill"]]), i=c["fill"], dir=c["side"], gross=res, c1=1e-4 * abs(c["entry"]) / c["R"],
                           R=c["R"], T=(c["tgt"] - c["entry"]) / c["R"], kind=c["kind"], sweep=c["sweep"], _c=c))
        busy = k
        if res > 0:
            won = stop_after_win
        elif res < 0:
            losses += 1
    return sorted(trades, key=lambda x: x["t"])


net = m19.net
random_direction = m19.random_direction
load_data = m19.load_data


def pct(r, risk=0.5):
    """Simple account % at risk% per trade and the maximum drawdown in %."""
    eq = np.cumsum(np.asarray(r) * risk)
    return eq[-1] if len(eq) else 0.0, float((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()) if len(eq) else 0.0


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "duka"
    data = load_data(src)
    BP = 0.25
    print(f"Data: {src}, " + ", ".join(f"{k} {D['date'][0]}…{D['date'][-1]}" for k, D in data.items()), f"· costs {BP} bp · risk 0.5%", flush=True)
    rows = []
    for et in ("1m", "5m"):
        for sw in (True, False):
            for btf in ("1h", "4h"):
                for rr in BUCKETS:
                    tr = run(data, et=et, sweep=sw, bias_tf=btf, rr=rr)
                    s = stat(net(tr, BP))
                    tot, dd = pct(net(tr, BP))
                    rows.append((et, sw, btf, rr, s, tot, dd))
                    print(f"  {et} · sweep {'yes' if sw else 'no '} · bias {btf} · target {rr:<6} {fmt(s)}  | account {tot:+.1f}%, drawdown {dd:.1f}%", flush=True)
    N = len(rows)
    print(f"\nVariants tested: {N} → t bar ≈ √(2·ln N) = {np.sqrt(2 * np.log(N)):.2f}")
    good = [r for r in rows if r[4]]
    best = max(good, key=lambda r: r[4]["t"])
    et, sw, btf, rr = best[:4]
    print(f"\n== Best by t: {et} · sweep {sw} · bias {btf} · target {rr}")
    tr = run(data, et=et, sweep=sw, bias_tf=btf, rr=rr)
    r = np.array(net(tr, BP))
    s = np.sort(r)
    print(f"  {fmt(stat(r))}")
    for k in (3, 5, 10):
        if len(s) > k: print(f"  without the top {k}: {s[:-k].mean():+.2f}R")
    for x in tr:
        x["year"] = str(pd.Timestamp(x["t"], unit="ms").year)
    for key, vals in (("year", ("2023", "2024", "2025", "2026")), ("sym", tuple(data)), ("kind", ("OB", "RB"))):
        for v in vals:
            sub = [v_ for v_, x in zip(r, tr) if x[key] == v]
            print(f"    {key}={v:<5} {fmt(stat(sub))}  | account {pct(sub)[0]:+.1f}%")
    t2 = pd.Timestamp("2024-11-21", tz="UTC").value // 10**6
    last2 = [v_ for v_, x in zip(r, tr) if x["t"] >= t2]
    print(f"  last 2 years: {fmt(stat(last2))}  | account {pct(last2)[0]:+.1f}%, drawdown {pct(last2)[1]:.1f}%")
    if stat(r):
        rnd = random_direction(data, tr, BP)
        a = stat(r)["avgR"]
        print(f"  random direction: median {rnd[100]:+.2f}R, 95% {rnd[190]:+.2f}R → random is no worse in {sum(x >= a for x in rnd) / len(rnd):.0%}")
    for name, kw in (("OB only", dict(trig=("ob",))), ("RB only", dict(trig=("rb",))), ("no confluence", dict(conf=False)),
                     ("no bias (control)", dict(bias="none")), ("trend only, no discount/level", dict(bias="trend"))):
        tr2 = run(data, et=et, sweep=sw, bias_tf=btf, rr=rr, **kw)
        print(f"  {name:<32} {fmt(stat(net(tr2, BP)))}  | account {pct(net(tr2, BP))[0]:+.1f}%", flush=True)
