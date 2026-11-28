"""
18 · ICT OTE: liquidity sweep → 1m MSS → limit at the proximal edge of an OB / FVG / RB in OTE 0.5–0.79.
Run:  python models/18-ict-ote/model.py

Rules fixed BEFORE the test (long described; short mirrored):
    1. Higher-timeframe bias (H4, 2-2 fractal swings):
         trend    — the last H4 structure break: an H4 close above the last swing high → uptrend;
         discount — the sweep extreme is below 50% of the H4 dealing range (last swing low → swing high);
         level    — the sweep extreme entered an unfilled bullish H4 FVG or went below the PDL (reaction from an HTF level).
       Three bias variants:  A = trend AND (discount OR level),  B = trend AND discount,  C = trend AND level.
    2. Kill zones (NY time): London 2:00–5:00 and NY AM 9:30–11:00. Limits live only inside them.
    3. Sweep: a minute trades through untaken liquidity against the bias — Asia low (20:00–0:00), London low
       (2:00–5:00, NY only), PDL, 15m swing low. Sweeps count from the kill-zone start −30 min.
    4. MSS: a 1m close above the last 1m swing high (2-2 fractal) formed BEFORE the sweep low; within 60 minutes.
    5. Discount leg = sweep low → highest high after it. OTE = 0.5–0.79 retracement of this leg.
    6. Triggers inside the leg: 1m FVG (proximal edge = top of the gap), OB (the last bearish candle before the break,
       proximal edge = its high), RB (the sweep-low candle with a wick ≥ 50% of its range, proximal edge = bottom of the body).
       The proximal edge must lie inside OTE and be untested. The one closest to price is used.
    7. Entry — limit at the proximal edge; stop — the trigger's distal edge; target — the discount leg high.
       A new high before the fill → the leg and the grid move; a low below the sweep → setup reset (new sweep).
    8. One position. At most 2 losses a day; after one winner the day is over. Everything flat by 15:55.

Simulation honesty: a limit fills only if price TRADED THROUGH it (low below the limit), and only from the minute
after it was placed; stop and target in the same minute = stop; if the stop is touched in the fill minute — a loss.
Default data — Dukascopy NAS100/US500 1m since 2023 (≈ NQ/ES, qm/duka.py); 'perp' — QQQ/SPY, 'yahoo' — NQ=F/ES=F ~30 days.
"""
import sys
from bisect import bisect_left
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm.scalp import load  # noqa: E402
from qm.setups import fmt, stat  # noqa: E402
from qm.intraday import Lcg  # noqa: E402

KZ = {"london": (120, 300), "ny": (570, 660)}     # kill zones in NY minutes
FLAT = 955                                        # 15:55 NY — flatten


# ---------------------------------------------------------------------------------------------- data preparation
def pivots(h, l, n=2):
    """n-n fractals: a high above n candles to the left and not below n to the right. Confirmed n candles later."""
    N = len(h)
    ph, pl = np.zeros(N, bool), np.zeros(N, bool)
    for k in range(n, N - n):
        if h[k] > h[k - n:k].max() and h[k] >= h[k + 1:k + n + 1].max():
            ph[k] = True
        if l[k] < l[k - n:k].min() and l[k] <= l[k + 1:k + n + 1].min():
            pl[k] = True
    return ph, pl


def bars(D, minutes):
    """Higher-timeframe candles from 1m bars (NY clock). Returns a dict of arrays + for every minute the index of the
    LAST CLOSED higher-timeframe candle (no lookahead)."""
    loc = pd.to_datetime(pd.Series(D["t"]), unit="ms", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    key = ((loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(minutes=minutes)).to_numpy()
    g = pd.DataFrame(dict(k=key, o=D["o"], h=D["h"], l=D["l"], c=D["c"], i=np.arange(len(key)))).groupby("k", sort=True)
    B = dict(o=g.o.first().to_numpy(), h=g.h.max().to_numpy(), l=g.l.min().to_numpy(), c=g.c.last().to_numpy(),
             last=g.i.last().to_numpy())                       # last minute of the higher-timeframe candle
    pos = np.searchsorted(g.k.first().index.to_numpy(), key)   # number of the higher-timeframe candle containing the minute
    B["closed"] = pos - 1                                      # the last fully closed one
    return B


def prepare(D):
    """Everything computed once per instrument: H4 bias, 15m swings, 1m swings, daily levels."""
    if "_ote" in D:
        return D["_ote"]
    h, l = D["h"], D["l"]
    ph1, pl1 = pivots(h, l)
    # --- H4: trend, dealing range, FVG (all on closed candles)
    H4 = bars(D, 240)
    hp, lp = pivots(H4["h"], H4["l"])
    n4 = len(H4["c"])
    trend, eq_lo, eq_hi = np.zeros(n4), np.full(n4, np.nan), np.full(n4, np.nan)
    sh = sl = None
    tr = 0
    for k in range(n4):
        if k >= 2 and hp[k - 2]: sh = H4["h"][k - 2]          # fractal confirmed at the close of candle k
        if k >= 2 and lp[k - 2]: sl = H4["l"][k - 2]
        if sh is not None and H4["c"][k] > sh: tr = 1
        if sl is not None and H4["c"][k] < sl: tr = -1
        trend[k] = tr
        if sh is not None and sl is not None:
            eq_lo[k], eq_hi[k] = sl, sh
    fvg_bull = [(k, H4["h"][k - 2], H4["l"][k]) for k in range(2, n4) if H4["l"][k] > H4["h"][k - 2]]     # (candle, bottom, top)
    fvg_bear = [(k, H4["h"][k], H4["l"][k - 2]) for k in range(2, n4) if H4["h"][k] < H4["l"][k - 2]]
    # --- 15m swings for liquidity pools
    M15 = bars(D, 15)
    hp15, lp15 = pivots(M15["h"], M15["l"])
    sw15_hi = [(M15["last"][k + 2], M15["h"][k]) for k in range(len(hp15) - 2) if hp15[k]]   # (confirmation minute, price)
    sw15_lo = [(M15["last"][k + 2], M15["l"][k]) for k in range(len(lp15) - 2) if lp15[k]]
    # --- days
    days = {}
    for i, (d, m) in enumerate(zip(D["date"], D["min"])):
        days.setdefault(d, [i, i])[1] = i
    wd = [d for d in sorted(days) if pd.Timestamp(d).dayofweek < 5]
    P = dict(ph1=ph1, pl1=pl1, H4=H4, trend=trend, eq_lo=eq_lo, eq_hi=eq_hi, fvg_bull=fvg_bull, fvg_bear=fvg_bear,
             sw15_hi=sw15_hi, sw15_lo=sw15_lo, days=days, wd=wd,
             ph1_idx=np.flatnonzero(ph1), pl1_idx=np.flatnonzero(pl1))
    D["_ote"] = P
    return P


def window(D, d, a, b):
    """Minute indices of day d with minute of day in [a, b)."""
    i0, i1 = D["_ote"]["days"][d]
    ix = np.arange(i0, i1 + 1)
    m = D["min"][ix]
    return ix[(m >= a) & (m < b)]


def prev_day(D, d):
    wd = D["_ote"]["wd"]
    k = wd.index(d)
    return wd[k - 1] if k > 0 else None


# ---------------------------------------------------------------------------------------------- one day, one direction
def scan_day(D, d, side, p):
    """Trade candidates for a day in one direction (side = +1 long, −1 short).
    For shorts prices are mirrored: high ↔ −low, and the same long-side code runs."""
    P = D["_ote"]
    s = side
    O, C = D["o"] * s, D["c"] * s
    Hh, Ll = (D["h"], D["l"]) if s > 0 else (-D["l"], -D["h"])
    mins = D["min"]
    piv_hi = P["ph1_idx"] if s > 0 else P["pl1_idx"]          # swing highs of the long world
    H4 = P["H4"]
    fvg = P["fvg_bull"] if s > 0 else [(k, -top, -bot) for k, bot, top in P["fvg_bear"]]
    sw_lo = P["sw15_lo"] if s > 0 else [(i, -x) for i, x in P["sw15_hi"]]

    pd_ = prev_day(D, d)
    if pd_ is None:
        return []
    i0, i1 = P["days"][d]
    q0, q1 = P["days"][pd_]
    pdl = Ll[q0:q1 + 1].min()
    # Asia = 20:00–24:00 of the previous calendar day
    yday = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    asia_ix = window(D, yday, 1200, 1440) if yday in P["days"] else np.array([], int)
    out = []
    for kz in p["kz"]:
        a, b = KZ[kz]
        ix = window(D, d, a - 30, FLAT + 1)
        if len(ix) < 60:
            continue
        start = ix[0]
        # liquidity pools (levels below price in the long world): (name, price, active from minute)
        pools = [("PDL", pdl, i0)]
        if len(asia_ix): pools.append(("Asia", Ll[asia_ix].min(), asia_ix[-1] + 1))
        if kz == "ny":
            lx = window(D, d, 120, 300)
            if len(lx): pools.append(("London", Ll[lx].min(), lx[-1] + 1))
        pools += [("15m", x, ci + 1) for ci, x in sw_lo if start - 1440 <= ci < ix[-1]]
        # was the pool already swept before the start
        live = []
        for nm, lvl, since in pools:
            if since <= start and since < start and Ll[since:start].size and Ll[since:start].min() < lvl:
                continue
            live.append([nm, lvl, since])
        st = None                       # setup state
        for j in ix:
            m = mins[j]
            if m >= b or m >= FLAT:
                break
            # --- 1) sweep
            swept = None
            for pl in live:
                if pl[2] <= j and Ll[j] < pl[1]:
                    swept = pl[0] if swept is None else swept
                    pl[2] = 10**12          # swept — no longer active
            if st is not None and Ll[j] < st["L"]:
                if swept is None and st["mss"] is None and st["sweep"] != "none":
                    swept = st["sweep"]     # the sweep goes deeper (no MSS yet) — same pool
                st = None                   # after an MSS, breaking the low = setup broken, a new sweep is needed
            if swept is not None and st is None:
                if True:
                    st = dict(L=Ll[j], iL=j, sweep=swept, mss=None, H=None, iH=None, order=None, t0=j)
            if st is None:
                if not p["sweep"] and m >= a:          # "no sweep" variant: the leg starts at the low of the last 30 minutes
                    lo_i = max(start, j - 30)
                    k_ = lo_i + int(np.argmin(Ll[lo_i:j + 1]))
                    if k_ < j:
                        st = dict(L=Ll[k_], iL=k_, sweep="none", mss=None, H=None, iH=None, order=None, t0=j)
                if st is None:
                    continue
            # --- 2) MSS
            if st["mss"] is None:
                if j - st["iL"] > 60:
                    st = None; continue
                k = bisect_left(piv_hi, st["iL"]) - 1
                while k >= 0 and piv_hi[k] + 2 > j:
                    k -= 1                                   # fractal not yet confirmed
                if k < 0:
                    continue
                ref = piv_hi[k]
                if ref < start - 240:
                    continue
                if C[j] > Hh[ref]:
                    st.update(mss=j, ref=ref)
                    seg = slice(st["iL"], j + 1)
                    st["iH"] = st["iL"] + int(np.argmax(Hh[seg])); st["H"] = Hh[st["iH"]]
                else:
                    continue
            # --- 3) a limit is already resting: fill
            o_ = st["order"]
            if o_ is not None and j > o_["placed"]:
                if Hh[j] > st["H"]:
                    pass                                    # new high — the leg is recomputed below, no fill
                elif Ll[j] < o_["lim"] and m < b:
                    lim, stop, tgt = o_["lim"], o_["stop"], st["H"]
                    out.append(dict(side=s, fill=j, entry=lim, stop=stop, tgt=tgt, kind=o_["kind"], sweep=st["sweep"],
                                    kz=kz, bias=bias_at(D, P, s, j, st["L"], pdl, fvg, H4), placed=o_["placed"]))
                    st = None
                    continue
            # --- 4) update the leg and pick a trigger
            if Hh[j] > st["H"]:
                st["H"], st["iH"] = Hh[j], j
            L, H = st["L"], st["H"]
            rng = H - L
            if rng <= 0:
                continue
            z50, z79 = H - p["ote"][0] * rng, H - p["ote"][1] * rng
            cand = []
            if "fvg" in p["trig"]:
                for k in range(st["iL"] + 2, j + 1):
                    if Ll[k] > Hh[k - 2]:
                        cand.append(("FVG", Ll[k], Hh[k - 2], k))
            if "ob" in p["trig"]:
                for k in range(st["mss"], max(st["iL"] - 5, start) - 1, -1):
                    if C[k] < O[k]:
                        cand.append(("OB", Hh[k], Ll[k], k)); break
            if "rb" in p["trig"]:
                k = st["iL"]
                body_lo = min(O[k], C[k])
                if Hh[k] - Ll[k] > 0 and (body_lo - Ll[k]) >= 0.5 * (Hh[k] - Ll[k]):
                    cand.append(("RB", body_lo, Ll[k], k))
            best = None
            for kind, prox, far, k in cand:
                if not (z79 <= prox <= z50) or far >= prox:
                    continue
                t0 = k + 1 if kind == "FVG" else st["mss"] + 1
                if t0 <= j and Ll[t0:j + 1].min() <= prox:
                    continue                                 # already tested
                if (prox - far) < p["minR_bp"] * 1e-4 * abs(C[j]):
                    continue
                if best is None or prox > best[1]:
                    best = (kind, prox, far, k)
            if best is None or m >= b:
                st["order"] = None
            else:
                st["order"] = dict(kind=best[0], lim=best[1], stop=best[2], placed=j)
    return out


def bias_at(D, P, s, j, L, pdl, fvg, H4):
    """Bias at minute j in the long world: trend, discount, level."""
    k4 = P["H4"]["closed"][j]
    if k4 < 3:
        return dict(trend=False, disc=False, lvl=False)
    tr = P["trend"][k4] * s > 0
    lo, hi = P["eq_lo"][k4], P["eq_hi"][k4]
    if s < 0:
        lo, hi = -hi, -lo
    disc = bool(np.isfinite(lo) and L < (lo + hi) / 2)
    lvl = L < pdl
    if not lvl:
        Hh, Ll = (H4["h"], H4["l"]) if s > 0 else (-H4["l"], -H4["h"])
        for k, bot, top in reversed(fvg):
            if k > k4:
                continue
            if k4 - k > 60:
                break
            if Ll[k + 1:k4 + 1].min() < bot if k + 1 <= k4 else False:
                continue                                     # FVG already fully filled
            if bot <= L <= top or (L < bot and L >= bot - (top - bot)):
                lvl = True; break
    return dict(trend=bool(tr), disc=disc, lvl=bool(lvl))


BIAS = {"A": lambda b: b["trend"] and (b["disc"] or b["lvl"]),
        "B": lambda b: b["trend"] and b["disc"],
        "C": lambda b: b["trend"] and b["lvl"],
        "trend": lambda b: b["trend"],
        "none": lambda b: True}


# ---------------------------------------------------------------------------------------------- trade execution
def walk(D, c):
    """A trade from the fill minute: stop / target / 15:55. Result in R before costs."""
    s, j, e, st, tg = c["side"], c["fill"], c["entry"], c["stop"], c["tgt"]
    h, l, cl, mins = D["h"], D["l"], D["c"], D["min"]
    R = abs(e - st)
    k = j
    while k < len(cl):
        hit_stop = (l[k] <= st) if s > 0 else (h[k] >= st)
        if hit_stop:
            return -1.0, k
        if k > j and ((h[k] >= tg) if s > 0 else (l[k] <= tg)):
            return abs(tg - e) / R, k
        if mins[k] >= FLAT and k > j:
            return (cl[k] - e) * s / R, k
        k += 1
    return (cl[-1] - e) * s / R, len(cl) - 1


def run(data, bias="A", kz=("london", "ny"), trig=("fvg", "ob", "rb"), ote=(0.5, 0.79), sweep=True, minR_bp=1.0,
        max_loss=2, stop_after_win=True):
    """All trades of the model across instruments (in R, before costs) + c1 = cost of 1 bp of price in R."""
    p = dict(kz=kz, trig=trig, ote=ote, sweep=sweep, minR_bp=minR_bp)
    trades = []
    for sym, D in data.items():
        P = prepare(D)
        key = (kz, trig, ote, sweep, minR_bp)
        if key not in P.setdefault("scans", {}):                        # the scan does not depend on bias and limits — run once
            P["scans"][key] = {d: [c for side in (1, -1) for c in scan_day(D, d, side, p)] for d in P["wd"]}
        for d in P["wd"]:
            cands = [dict(c) for c in P["scans"][key][d] if BIAS[bias](c["bias"])]
            cands.sort(key=lambda c: c["fill"])
            busy, losses, won = -1, 0, False
            for c in cands:
                if c["fill"] <= busy or won or losses >= max_loss:
                    continue
                c["entry"], c["stop"], c["tgt"] = (c["entry"] * c["side"], c["stop"] * c["side"], c["tgt"] * c["side"])
                res, k = walk(D, c)
                R = abs(c["entry"] - c["stop"])
                trades.append(dict(sym=sym, t=int(D["t"][c["fill"]]), i=c["fill"], dir=c["side"], entry=c["entry"], gross=res, c1=1e-4 * c["entry"] / R,
                                   R=R, T=abs(c["tgt"] - c["entry"]) / R, kind=c["kind"], sweep=c["sweep"], kz=c["kz"]))
                busy = k
                if res > 0:
                    won = stop_after_win
                else:
                    losses += 1
    return sorted(trades, key=lambda x: x["t"])


def net(trades, cost_bp):
    return [x["gross"] - cost_bp * x["c1"] for x in trades]


def random_direction(data, trades, cost_bp, runs=200, seed=2024):
    """Same entry time and price, same stop and target in R, coin-flip direction."""
    rnd = Lcg(seed)
    out = []
    for _ in range(runs):
        tot = 0.0
        for x in trades:
            d = 1 if rnd() < 0.5 else -1
            D = data[x["sym"]]
            e = x["entry"]
            c = dict(side=d, fill=x["i"], entry=e, stop=e - d * x["R"], tgt=e + d * x["T"] * x["R"])
            r, _ = walk(D, c)
            tot += r - cost_bp * x["c1"]
        out.append(tot / len(trades))
    return sorted(out)


def load_data(src="duka"):
    """duka — Dukascopy NAS100/US500 CFD since 2023 (≈ NQ/ES), yahoo — NQ=F/ES=F futures for ~30 days, perp — QQQ/SPY."""
    if src == "perp":
        return {s: load(s) for s in ["QQQ", "SPY"]}
    from qm import duka
    return {s: duka.load(s, source=src) for s in ["NQ", "ES"]}


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "duka"
    data = load_data(src)
    print(f"Data: {src}, " + ", ".join(f"{k} {D['date'][0]}…{D['date'][-1]}" for k, D in data.items()))
    for b in ["A", "B", "C"]:
        tr = run(data, bias=b)
        print(f"== 18 · ICT OTE, bias {b}  ({len(tr)} trades)")
        for c in (0.0, 0.4, 0.6):
            print(f"  costs {c:.1f} bp: {fmt(stat(net(tr, c)))}")
        if tr:
            print(f"  cost of 1 bp in R: median {np.median([x['c1'] for x in tr]):.2f}R;  "
                  f"mean target {np.mean([x['T'] for x in tr]):.1f}R")
            a = stat(net(tr, 0.4))
            if a:
                rnd = random_direction(data, tr, 0.4)
                print(f"  random direction (0.4 bp): median {rnd[len(rnd) // 2]:+.2f}R, 95% {rnd[int(len(rnd) * .95)]:+.2f}R"
                      f" → random is no worse in {sum(x >= a['avgR'] for x in rnd) / len(rnd):.0%}")
            for x in tr:
                x["year"] = str(pd.Timestamp(x["t"], unit="ms").year)
            for key, vals in (("kind", ("FVG", "OB", "RB")), ("kz", ("london", "ny")), ("sym", tuple(data)),
                              ("year", tuple(sorted({x["year"] for x in tr})))):
                for v in vals:
                    print(f"    {key}={v:<7} {fmt(stat(net([x for x in tr if x[key] == v], 0.4)))}")
        print()
    print("== Filter checks (bias A, 0.4 bp)")
    for name, kw in [("bias C, OB only, NY only", dict(bias="C", trig=("ob",), kz=("ny",))),
                     ("bias A, OB only", dict(trig=("ob",))),
                     ("no bias (any direction)", dict(bias="none")), ("H4 trend only", dict(bias="trend")),
                     ("no sweep", dict(sweep=False)), ("OTE 0.62–0.79", dict(ote=(0.62, 0.79))),
                     ("min. stop 2 bp", dict(minR_bp=2.0)), ("min. stop 0.5 bp", dict(minR_bp=0.5)),
                     ("no daily trade limit", dict(max_loss=99, stop_after_win=False))]:
        print(f"  {name:<34} {fmt(stat(net(run(data, **kw), 0.4)))}")
