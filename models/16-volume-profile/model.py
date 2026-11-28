"""
16 · Volume profile: three classic setups on the prior-day profile.   Run:  python models/16-volume-profile/model.py

The profile is built on the US regular session (9:30–16:00 NY) from 1m bars: each minute's volume is spread evenly across
the price bins between its low and high (bin = 2 bp of price). Hence:
    POC — the price with the most volume;  Value Area (VA) — the zone around the POC holding 70% of volume;  VAH / VAL — its edges.

Three hypotheses (rules fixed BEFORE the test, all on the PRIOR day's profile levels):
    A · "80% rule" (Dalton): the day opened outside the VA, price came back inside and two consecutive 30-minute bars closed inside
        → entry toward the opposite VA edge. Stop beyond the re-entry edge by 25% of the VA width.
        Target — the opposite edge. One signal a day.
    B · VA-edge fade: the day opened inside the VA; a 5m bar pierced the VAH (VAL) and closed back inside
        → entry against the pierce, target — POC, stop beyond the pierce extreme + 10% of the VA width. ≤ 2 signals a day.
    C · Acceptance beyond the VA (breakout, the counter-hypothesis to B): the day opened inside the VA; the first 30-minute bar closing outside the VA
        → entry with the breakout, stop 25% of the VA width inside the zone, target 2R. One signal a day.
Everywhere: skip if the target is less than 1R away; market entry at the minute close; signals until 15:30; exit by 15:55.
Common rules (hold ≥ 2 min, stop before target within a minute, costs in R) — qm/scalp.py.
Volume comes from the QQQ/SPY perps (NQ/ES proxy); the shape of their daily profile resembles the exchange one, but it is an approximation.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402

from qm.scalp import load, report  # noqa: E402

RTH0, RTH1 = 570, 960          # 9:30 and 16:00 NY in minutes


def sessions(D):
    """Regular-session minute indices by day: {date: [i, ...]} in time order."""
    out = {}
    for i, (d, m) in enumerate(zip(D["date"], D["min"])):
        if RTH0 <= m < RTH1:
            out.setdefault(d, []).append(i)
    return {d: ix for d, ix in out.items() if len(ix) >= 300}        # incomplete days (holidays, data gaps) — skipped


def profile(D, ix, bin_bp=2.0, va=0.70):
    """POC, VAH, VAL of one day."""
    h, l, v = D["h"][ix], D["l"][ix], D["v"][ix]
    lo, hi = l.min(), h.max()
    step = bin_bp * 1e-4 * D["c"][ix[0]]
    vol = np.zeros(int((hi - lo) / step) + 2)
    for a_, b_, x in zip(((l - lo) / step).astype(int), ((h - lo) / step).astype(int), v):
        vol[a_:b_ + 1] += x / (b_ - a_ + 1)                          # a minute's volume spread evenly over its range
    poc = int(np.argmax(vol))
    a = b = poc
    tot, need = vol[poc], va * vol.sum()
    while tot < need:                                                # grow the zone toward the larger volume
        up = vol[b + 1] if b + 1 < len(vol) else -1
        dn = vol[a - 1] if a > 0 else -1
        if up >= dn: b += 1; tot += up
        else: a -= 1; tot += dn
    return dict(poc=lo + (poc + 0.5) * step, vah=lo + (b + 1) * step, val=lo + a * step)


def levels(D, bin_bp=2.0, va=0.70):
    """For every day — the profile of the PREVIOUS trading day (no lookahead)."""
    S = sessions(D)
    days = sorted(S)
    out = {}
    for k in range(1, len(days)):
        out[days[k]] = profile(D, np.array(S[days[k - 1]]), bin_bp, va)
    return S, out


def periods(D, ix, n):
    """Split a day into n-minute periods: list of lists of minute indices."""
    g = {}
    for i in ix:
        g.setdefault((D["min"][i] - RTH0) // n, []).append(i)
    return [g[k] for k in sorted(g)]


def signals(D, setup="A", bin_bp=2.0, va=0.70, stop_k=None, T=2.0):
    key = (bin_bp, va)
    if D.get("_vp_key") != key:
        D["_vp"], D["_vp_key"] = levels(D, bin_bp, va), key
    S, L = D["_vp"]
    o, h, l, c, mins = D["o"], D["h"], D["l"], D["c"], D["min"]
    out = []
    for d, ix in S.items():
        if d not in L:
            continue
        P = L[d]
        vah, val, poc, w = P["vah"], P["val"], P["poc"], P["vah"] - P["val"]
        op = o[ix[0]]
        inside = lambda x: val < x < vah
        if setup == "A":
            if inside(op):
                continue
            k_ = 0.25 if stop_k is None else stop_k
            d_ = -1 if op >= vah else 1                              # opened above the VA → expect a move down to the VAL
            per = periods(D, ix, 30)
            for p in range(1, len(per)):
                if inside(c[per[p - 1][-1]]) and inside(c[per[p][-1]]):
                    i = per[p][-1]
                    if mins[i] > 930:
                        break
                    stop = vah + k_ * w if d_ < 0 else val - k_ * w
                    target = val if d_ < 0 else vah
                    R = abs(c[i] - stop)
                    if R > 0 and (target - c[i]) * d_ >= R:
                        out.append(dict(i=i, dir=d_, stop=stop, target=target, max_bars=400))
                    break
        elif setup == "B":
            if not inside(op):
                continue
            k_ = 0.10 if stop_k is None else stop_k
            per, n = periods(D, ix, 5), 0
            for p in range(1, len(per)):
                i = per[p][-1]
                if mins[i] > 930 or n >= 2:
                    break
                hi_, lo_, cl, prev = h[per[p]].max(), l[per[p]].min(), c[i], c[per[p - 1][-1]]
                for d_, poke, back, came, ext in ((-1, hi_ > vah, cl < vah, prev <= vah, hi_), (1, lo_ < val, cl > val, prev >= val, lo_)):
                    if poke and back and came:
                        stop = ext - d_ * k_ * w
                        R = abs(cl - stop)
                        if R > 0 and (poc - cl) * d_ >= R:
                            out.append(dict(i=i, dir=d_, stop=stop, target=poc, max_bars=400)); n += 1
        elif setup == "C":
            if not inside(op):
                continue
            k_ = 0.25 if stop_k is None else stop_k
            for pr in periods(D, ix, 30):
                i = pr[-1]
                if mins[i] > 930:
                    break
                if not inside(c[i]):
                    d_ = 1 if c[i] >= vah else -1
                    stop = vah - k_ * w if d_ > 0 else val + k_ * w
                    R = abs(c[i] - stop)
                    if R > 0 and (c[i] - stop) * d_ > 0:
                        out.append(dict(i=i, dir=d_, stop=stop, target=c[i] + d_ * T * R, max_bars=400))
                    break
    return sorted(out, key=lambda s: s["i"])


NAMES = {"A": "A · 80% rule (back into the VA → to the other edge)", "B": "B · VA-edge fade → to the POC", "C": "C · acceptance beyond the VA → with the breakout, 2R"}

if __name__ == "__main__":
    data = {s: load(s) for s in ["QQQ", "SPY"]}
    for st in "ABC":
        report(f"16 · Volume profile, {NAMES[st]}", data, lambda D, st=st: signals(D, st),
               [("Value Area 60% (base 70%)", lambda D, st=st: signals(D, st, va=0.60)),
                ("Value Area 80%", lambda D, st=st: signals(D, st, va=0.80)),
                ("4 bp bin (base 2)", lambda D, st=st: signals(D, st, bin_bp=4.0)),
                ("stop ×2 farther", lambda D, st=st: signals(D, st, stop_k={"A": 0.5, "B": 0.2, "C": 0.5}[st])),
                ("stop ×0.5 closer", lambda D, st=st: signals(D, st, stop_k={"A": 0.125, "B": 0.05, "C": 0.125}[st]))])
        print()
