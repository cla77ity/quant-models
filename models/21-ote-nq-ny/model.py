"""
21 · OTE NQ NY AM — Fibonacci from any wave.   Run:  python models/21-ote-nq-ny/model.py

Rules (long; short mirrored):
    1. NQ only, NY AM only: limits live 9:30–11:00 NY. Exit — stop, target or 15:55.
    2. Any noticeable 1m wave: the highest high X over the last hour and the lowest low O before it,
       size X − O ≥ 4 ATR(1m), a pullback after the high (no MSS or sweep needed).
    3. OTE 0.618–0.79 retracement of this wave.
    4. Triggers ANYWHERE in the wave (between O and X): OB — a bearish candle (zone high…low), RB — a candle with a lower wick
       ≥ 50% (zone body bottom…low). Limit at the PROXIMAL edge if it is inside OTE and untouched by the pullback; stop — the DISTAL edge.
       The one closest to price is used.
    5. The OTE level is backed by confluence: inside the trigger zone (±25% of its width) lies the CE of an untouched
       5m / 15m / 1H / 4H PD array (FVG, OB, RB). A "no confluence" variant is for comparison.
    6. 4H bias: with the 4H trend — any wave; AGAINST the 4H trend (reversal) — only if the wave low swept
       opposite-side liquidity (PDL, Asia low, London low, an untaken 15m swing low) that was intact before.
       Confirmation (trigger in OTE + confluence) is always required.
    7. Target — the nearest liquidity above (wave high, Asia/London highs, PDH, untaken 15m/1H swing highs),
       but at least +1% of the account = 2R at 0.5% risk. Trades are never skipped because of RR.
    8. Day: one position, at most 3 losses, after the first winner the day is over.
Honesty: a limit fills only if price traded through it, on the minute AFTER the calculation; if the wave high was exceeded in that
same minute — no fill (the grid moves); the stop is checked in the entry minute, the target is not; stop+target in a minute = stop.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm.setups import fmt, stat  # noqa: E402

_spec = importlib.util.spec_from_file_location("m20_for_21", ROOT / "models/20-ict-ote-ny/model.py")
m20 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m20)
m19 = m20.m19

KZ0, KZ1, FLAT = 570, 660, 955
P0 = dict(legBars=60, legATR=4.0, ote=(0.618, 0.79), conf=True, minR_bp=1.0)


def prepare(W):
    if "_21" in W:
        return W["_21"]
    P20 = m20.prepare(W)
    H15 = m20.htf(W, 15)
    mins = W["min"]
    dk = P20["P19"]["dk"]
    days = {}
    for i in np.flatnonzero((mins >= KZ0 - 60) & (mins < KZ1)):
        days.setdefault(dk[i], []).append(i)
    P = dict(P20=P20, H15=H15, days=days)
    W["_21"] = P
    return P


def setup(W, P, j, p):
    """Limit for minute j+1 from data up to the close of minute j (or None)."""
    h, l, o, c, atr = W["h"], W["l"], W["o"], W["c"], W["atr"]
    A = atr[j]
    if not np.isfinite(A) or A <= 0:
        return None
    a = j - p["legBars"]
    iX = a + int(np.argmax(h[a:j + 1]))
    if iX == j or iX <= a:
        return None
    iO = a + int(np.argmin(l[a:iX + 1]))
    X, O = h[iX], l[iO]
    s = X - O
    if s < p["legATR"] * A or iO == iX:
        return None
    pb = l[iX + 1:j + 1].min()
    zh, zl = X - p["ote"][0] * s, X - p["ote"][1] * s
    if pb < zl:
        return None                                          # the pullback already went through OTE
    k = np.arange(iO, iX + 1)
    bl = np.minimum(o[k], c[k])
    rg = h[k] - l[k]
    ob = c[k] < o[k]
    rb = (rg > 0) & (bl - l[k] >= 0.5 * rg)
    prox = np.concatenate([h[k][ob], bl[rb]])
    far = np.concatenate([l[k][ob], l[k][rb]])
    kind = ["OB"] * int(ob.sum()) + ["RB"] * int(rb.sum())
    tk = np.concatenate([k[ob], k[rb]])
    ok = (prox >= zl) & (prox <= zh) & (prox < pb) & (far < prox) & (prox - far >= p["minR_bp"] * 1e-4 * abs(prox))
    if not ok.any():
        return None
    P19 = P["P20"]["P19"]
    for q in np.argsort(-prox):                              # from the one closest to price
        if not ok[q]:
            continue
        conf = []
        if p["conf"]:
            w = 0.25 * (prox[q] - far[q])
            conf = sorted({f"{z[2]} {z[1]}" for z in m19.active(P19, j, W["t"][j], far[q] - w, prox[q] + w)})
            if not conf:
                continue
        return dict(lim=prox[q], stop=far[q], kind=kind[q], trig=int(tk[q]), X=X, O=O, iX=iX, iO=iO, conf=conf)
    return None


def trend_at(Hd, minute):
    k = Hd["B"]["closed"][minute]
    return Hd["trend"][k] > 0 if k >= 3 else False


def swept_at(W, P, iO, O, d):
    """Did the wave low O sweep opposite-side liquidity: PDL, Asia low, London low, an untaken 15m swing low.
    The level must be intact until the low candle (nobody broke it before iO)."""
    P19, P20 = P["P20"]["P19"], P["P20"]
    l = W["l"]
    d0 = int(np.searchsorted(P19["dk"], d))                 # first minute of the trading day
    pools = []
    pv = P19["prev"].get(d)
    if pv is not None: pools.append(("PDL", P19["day_lo"][pv]))
    if d in P20["asia_lo"]: pools.append(("Asia", P20["asia_lo"][d]))
    if d in P20["lon_lo"]: pools.append(("London", P20["lon_lo"][d]))
    lo_before = l[d0:iO].min() if iO > d0 else np.inf
    for nm, lvl in pools:
        if O < lvl <= lo_before:
            return nm
    if m19.untaken(W, P19["sw_lo"], P19["sw_lo_i"], iO - 1, O, np.inf, below=True):
        return "15m"
    return None


def targets(W, P, f, entry, X, d):
    P19 = P["P20"]["P19"]
    tg = [X]
    pv = P19["prev"].get(d)
    if pv is not None: tg.append(P19["day_hi"][pv])
    if d in P19["asia_hi"]: tg.append(P19["asia_hi"][d])
    if d in P19["lon_hi"]: tg.append(P19["lon_hi"][d])
    tg += m19.untaken(W, P19["sw_hi"], P19["sw_hi_i"], f, entry, np.inf, below=False)
    Hh = P["P20"]["H"]["1h"]
    tg += m19.untaken(W, Hh["sw"], Hh["sw_i"], f, entry, np.inf, below=False, horizon=10 * 1440)
    return sorted({x for x in tg if x > entry})


def scan(W, p):
    """Trade candidates of one world: every limit fill (day rules are applied later)."""
    P = prepare(W)
    h, l, mins = W["h"], W["l"], W["min"]
    out = []
    for d, ix in sorted(P["days"].items()):
        used = set()
        for j in ix:
            if j + 1 >= len(mins) or not (KZ0 - 1 <= mins[j] < KZ1 - 1) or j < p["legBars"]:
                continue
            s = setup(W, P, j, p)
            if s is None or (s["iX"], s["trig"]) in used:
                continue
            f = j + 1
            if h[f] > s["X"] or not (l[f] < s["lim"]):
                continue
            used.add((s["iX"], s["trig"]))
            P20 = P["P20"]
            s.update(fill=f, entry=s["lim"], R=s["lim"] - s["stop"], day=d,
                     tr15=trend_at(P["H15"], f), tr1h=trend_at(P20["H"]["1h"], f), tr4h=trend_at(P20["H"]["4h"], f),
                     swept=swept_at(W, P, s["iO"], s["O"], d),
                     targets=targets(W, P, f, s["lim"], s["X"], d))
            out.append(s)
    return out


def candidates(data, p):
    key = tuple(sorted((k, str(v)) for k, v in p.items()))
    out = []
    for sym, D in data.items():
        cache = D.setdefault("_scan21", {})
        if key not in cache:
            res = []
            for side in (1, -1):
                ws = D.setdefault("_w19", {})
                W = ws.get(side) or ws.setdefault(side, m19.world(D, side))
                for c in scan(W, p):
                    c.update(side=side, sym=sym)
                    res.append(c)
            cache[key] = res
        out += cache[key]
    return out


BIAS = {"none": lambda c: True, "any": lambda c: c["tr15"] or c["tr1h"] or c["tr4h"], "15m": lambda c: c["tr15"],
        "1h": lambda c: c["tr1h"], "4h": lambda c: c["tr4h"],
        "4h+rev": lambda c: c["tr4h"] or c["swept"] is not None,           # with the 4H trend OR a reversal after a sweep
        "rev": lambda c: (not c["tr4h"]) and c["swept"] is not None,       # reversals after a sweep only
        "all": lambda c: c["tr15"] and c["tr1h"] and c["tr4h"]}


def pick_target(c, mode, minRR=2.0):
    need = c["entry"] + minRR * c["R"]
    near = c["targets"][0] if c["targets"] else need
    if mode == "max":                                        # nearest liquidity, but at least 2R
        return max(near, need)
    if mode == "liq2":                                       # first liquidity beyond 2R (none — 2R)
        return next((x for x in c["targets"] if x >= need), need)
    return need                                              # fixed 2R


def run(data, bias="4h+rev", tgt="max", minRR=2.0, max_loss=3, stop_after_win=True, **kw):
    p = {**P0, **kw}
    cs = sorted([c for c in candidates(data, p) if BIAS[bias](c)], key=lambda c: (c["sym"], c["day"], c["fill"]))
    trades, cur = [], None
    for c in cs:
        g = (c["sym"], c["day"])
        if g != cur:
            cur, busy, losses, won = g, -1, 0, False
        if c["fill"] <= busy or won or losses >= max_loss:
            continue
        W = data[c["sym"]]["_w19"][c["side"]]
        cc = dict(c, tgt=pick_target(c, tgt, minRR))
        res, k = m19.walk(W, cc, be=False)
        trades.append(dict(sym=c["sym"], t=int(W["t"][c["fill"]]), i=c["fill"], dir=c["side"], gross=res, c1=1e-4 * abs(c["entry"]) / c["R"],
                           R=c["R"], T=(cc["tgt"] - c["entry"]) / c["R"], kind=c["kind"], _c=cc))
        busy = k
        if res > 0:
            won = stop_after_win
        elif res < 0:
            losses += 1
    return sorted(trades, key=lambda x: x["t"])


net = m19.net
random_direction = m19.random_direction
pct = m20.pct


def load_data(src="duka"):
    if src == "perp":
        return {"QQQ": m19.m18.load_data("perp")["QQQ"]}
    from qm import duka
    return {"NQ": duka.load("NQ", source=src)}


def weeks_of(data):
    D = next(iter(data.values()))
    return (D["t"][-1] - D["t"][0]) / 1000 / 86400 / 7


def show(name, tr, data, bp=0.25):
    r = net(tr, bp)
    tot, dd = pct(r)
    print(f"  {name:<40} {len(tr) / weeks_of(data):.1f}/wk  {fmt(stat(r))}  | account {tot:+.1f}%, DD {dd:.1f}%", flush=True)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "duka"
    data = load_data(src)
    BP = 0.25
    D = data["NQ"]
    print(f"Data: {src}, NQ {D['date'][0]}…{D['date'][-1]} · costs {BP} bp · risk 0.5% (1R = 0.5% of the account)", flush=True)
    tr = run(data)
    r = np.array(net(tr, BP))
    print("== Main version: 4H trend or reversal after a sweep; OB/RB trigger in OTE + confluence; target = liquidity, but ≥ 2R")
    show("main", tr, data, BP)
    for bp in (0.0, 0.4):
        print(f"    costs {bp} bp: {fmt(stat(net(tr, bp)))}")
    print(f"  median stop {np.median([x['R'] for x in tr]):.1f} pt, median target {np.median([x['T'] for x in tr]):.1f}R, "
          f"1 bp = {np.median([x['c1'] for x in tr]):.2f}R")
    s = np.sort(r)
    print("  without the top 5 / 10 / 20: " + " / ".join(f"{s[:-k].mean():+.2f}R" for k in (5, 10, 20)))
    for x in tr:
        x["year"] = str(pd.Timestamp(x["t"], unit="ms").year)
    for key, vals in (("year", ("2023", "2024", "2025", "2026")), ("kind", ("OB", "RB")), ("dir", (1, -1))):
        for v in vals:
            sub = [v_ for v_, x in zip(r, tr) if x[key] == v]
            print(f"    {key}={v!s:<5} {fmt(stat(sub))}  | account {pct(sub)[0]:+.1f}%")
    t2 = pd.Timestamp("2024-11-21", tz="UTC").value // 10**6
    l2 = [v_ for v_, x in zip(r, tr) if x["t"] >= t2]
    print(f"  last 2 years: {fmt(stat(l2))}  | account {pct(l2)[0]:+.1f}%, DD {pct(l2)[1]:.1f}%")
    rnd = random_direction(data, tr, BP)
    print(f"  random direction: median {rnd[100]:+.2f}R, 95% {rnd[190]:+.2f}R → random is no worse in {sum(x >= r.mean() for x in rnd) / len(rnd):.0%}")
    print("== Decomposition (all with confluence and a trigger in OTE)")
    for name, kw in [("4H trend only", dict(bias="4h")), ("reversals after a sweep only", dict(bias="rev")),
                     ("control: any trades, no bias", dict(bias="none"))]:
        show(name, run(data, **kw), data, BP)
