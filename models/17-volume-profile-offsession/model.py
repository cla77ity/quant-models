"""
17 · Volume profile outside session opens.   Run:  python models/17-volume-profile-offsession/model.py

The same three setups as model 16 (A — 80% rule, B — VA-edge fade to the POC, C — acceptance beyond the VA), but:
    • round-the-clock trading over the CME trading day: 18:00 NY → 16:55 NY the next day, weekdays only;
    • the profile is the whole previous CME trading day (24 hours), not just the US session;
    • the "day open" for the setups is the price at 18:00 NY;
    • NO entries in the first hour of each major session:
          Asia     — Tokyo 9:00–10:00 (JST),
          London   — 8:00–9:00 London time,
          New York — 9:30–10:30 New York time
      (local time, DST handled). A signal falling into that hour is skipped, not deferred;
    • signals until 16:00 NY, everything flat at 16:55 NY (CME break), hold ≥ 2 minutes, stop before target within a minute.
Control: the same model WITHOUT the first-hour block — to see what the filter itself adds.
Rules fixed before the test. Volume comes from the QQQ/SPY perps (NQ/ES proxy): overnight it is thinner than on the exchange, an approximation.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm.intraday import Lcg, ny  # noqa: E402
from qm.scalp import load  # noqa: E402
from qm.setups import fmt, stat  # noqa: E402

# profile (POC / VAH / VAL) — the same function as in model 16
_spec = importlib.util.spec_from_file_location("vp16", ROOT / "models" / "16-volume-profile" / "model.py")
vp16 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vp16)

DAY_END, LAST_ENTRY = 16 * 60 + 55, 16 * 60          # 16:55 and 16:00 NY
OPENS = [("Asia/Tokyo", 9 * 60, "Asia"), ("Europe/London", 8 * 60, "London"), ("America/New_York", 9 * 60 + 30, "New York")]


def local_minutes(t_ms, tz):
    ts = pd.to_datetime(pd.Series(np.asarray(t_ms, dtype=np.int64)), unit="ms", utc=True).dt.tz_convert(tz)
    return (ts.dt.hour * 60 + ts.dt.minute).to_numpy()


def prepare(D):
    """Once per instrument: the CME trading day of every minute, blocked minutes (first hour of sessions)."""
    if "_cme" in D:
        return
    d, _, dow = ny(np.asarray(D["t"]) + 6 * 3_600_000)               # 18:00 NY = start of the next trading day
    D["_cme"], D["_cme_dow"] = d, dow
    blocked = np.zeros(len(D["t"]), bool)
    for tz, start, _ in OPENS:
        m = local_minutes(D["t"], tz)
        blocked |= (m >= start) & (m < start + 60)
    D["_blocked"] = blocked
    days = {}
    for i, (k, w) in enumerate(zip(d, dow)):
        if w < 5:                                                      # weekdays only (the CFD market is closed at weekends)
            days.setdefault(k, []).append(i)
    D["_days"] = {k: np.array(v) for k, v in days.items() if len(v) >= 1200}   # an almost complete day (≥ 20 h)
    keys = sorted(D["_days"])
    D["_prev"] = {keys[j]: keys[j - 1] for j in range(1, len(keys))}


def periods(D, ix, n):
    """n-minute periods from the start of the trading day (18:00 NY)."""
    mins_from_open = ((D["min"][ix] - 18 * 60) % 1440)
    g = {}
    for i, m in zip(ix, mins_from_open):
        g.setdefault(m // n, []).append(i)
    return [g[k] for k in sorted(g)]


def signals(D, setup="B", bin_bp=2.0, va=0.70, stop_k=None, T=2.0, block=True):
    prepare(D)
    key = (bin_bp, va)
    if D.get("_vp17_key") != key:
        D["_vp17"] = {k: vp16.profile(D, D["_days"][p], bin_bp, va) for k, p in D["_prev"].items()}
        D["_vp17_key"] = key
    o, h, l, c, mins = D["o"], D["h"], D["l"], D["c"], D["min"]
    ok = lambda i: mins[i] <= LAST_ENTRY or mins[i] >= 18 * 60       # entries from 18:00 to 16:00 the next day
    out = []
    for k, ix in D["_days"].items():
        if k not in D["_vp17"]:
            continue
        P = D["_vp17"][k]
        vah, val, poc, w = P["vah"], P["val"], P["poc"], P["vah"] - P["val"]
        inside = lambda x: val < x < vah
        op = o[ix[0]]
        cand = []
        if setup == "A" and not inside(op):
            k_ = 0.25 if stop_k is None else stop_k
            d_ = -1 if op >= vah else 1
            per = periods(D, ix, 30)
            for p in range(1, len(per)):
                if inside(c[per[p - 1][-1]]) and inside(c[per[p][-1]]):
                    i = per[p][-1]
                    stop = vah + k_ * w if d_ < 0 else val - k_ * w
                    target = val if d_ < 0 else vah
                    cand.append((i, d_, stop, target))
                    break
        elif setup == "B" and inside(op):
            k_ = 0.10 if stop_k is None else stop_k
            per, n = periods(D, ix, 5), 0
            for p in range(1, len(per)):
                i = per[p][-1]
                hi_, lo_, cl, prev = h[per[p]].max(), l[per[p]].min(), c[i], c[per[p - 1][-1]]
                for d_, poke, back, came, ext in ((-1, hi_ > vah, cl < vah, prev <= vah, hi_), (1, lo_ < val, cl > val, prev >= val, lo_)):
                    if poke and back and came and n < 2:
                        cand.append((i, d_, ext - d_ * k_ * w, poc)); n += 1
        elif setup == "C" and inside(op):
            k_ = 0.25 if stop_k is None else stop_k
            for pr in periods(D, ix, 30):
                i = pr[-1]
                if not inside(c[i]):
                    d_ = 1 if c[i] >= vah else -1
                    stop = vah - k_ * w if d_ > 0 else val + k_ * w
                    if (c[i] - stop) * d_ > 0:
                        cand.append((i, d_, stop, c[i] + d_ * T * abs(c[i] - stop)))
                    break
        for i, d_, stop, target in cand:
            if not ok(i) or (block and D["_blocked"][i]):
                continue                                               # first hour of a session / end of day — skip
            R = abs(c[i] - stop)
            if R > 0 and (target - c[i]) * d_ >= R:
                out.append(dict(i=int(i), dir=d_, stop=stop, target=target, day=k))
    return sorted(out, key=lambda s: s["i"])


def walk(D, s, min_hold=2):
    """A trade from the close of minute i to the stop / target / 16:55 NY of its trading day."""
    h, l, c, mins, day = D["h"], D["l"], D["c"], D["min"], D["_cme"]
    i, d, stop, target = s["i"], s["dir"], s["stop"], s["target"]
    entry, R = c[i], abs(c[i] - s["stop"])
    for k in range(i + 1, len(c)):
        if day[k] != s["day"] or DAY_END <= mins[k] < 18 * 60:
            return (c[k - 1] - entry) * d / R, k - 1
        if (l[k] <= stop) if d > 0 else (h[k] >= stop):
            return -1.0, k
        if k - i >= min_hold and ((h[k] >= target) if d > 0 else (l[k] <= target)):
            return (target - entry) * d / R, k
    return (c[-1] - entry) * d / R, len(c) - 1


def simulate(D, sigs, max_day=10):
    trades, busy, per_day = [], -1, {}
    for s in sigs:
        if s["i"] <= busy or per_day.get(s["day"], 0) >= max_day:
            continue
        res, k = walk(D, s)
        entry = D["c"][s["i"]]
        R = abs(entry - s["stop"])
        trades.append(dict(sym=D["sym"], i=s["i"], t=int(D["t"][s["i"]]), dir=s["dir"], gross=res, c1=1e-4 * entry / R,
                           stop=s["stop"], target=s["target"], day=s["day"], min=int(D["min"][s["i"]])))
        busy = k
        per_day[s["day"]] = per_day.get(s["day"], 0) + 1
    return trades


def run(data, setup, bp=0.6, **kw):
    tr = sorted([t for D in data.values() for t in simulate(D, signals(D, setup, **kw))], key=lambda x: x["t"])
    for t in tr:
        t["res"] = t["gross"] - bp * t["c1"]
    return tr


def random_direction(data, trades, bp=0.6, runs=200, seed=2024):
    """Same entry, stop and target in R, coin-flip direction."""
    rnd = Lcg(seed)
    out = []
    for _ in range(runs):
        tot = 0.0
        for t in trades:
            D = data[t["sym"]]
            d = 1 if rnd() < 0.5 else -1
            e = D["c"][t["i"]]
            R = abs(e - t["stop"])
            T = abs(t["target"] - e) / R
            res, _ = walk(D, dict(i=t["i"], dir=d, stop=e - d * R, target=e + d * T * R, day=t["day"]))
            tot += res - bp * t["c1"]
        out.append(tot / len(trades))
    return sorted(out)


def session_of(m):
    """Which session an NY minute belongs to (for the result breakdown)."""
    if m >= 18 * 60 or m < 3 * 60: return "Asia"
    if m < 9 * 60 + 30: return "London"
    return "New York"


NAMES = {"A": "A · 80% rule", "B": "B · VA-edge fade → POC", "C": "C · acceptance beyond the VA → breakout 2R"}

if __name__ == "__main__":
    data = {s: load(s) for s in ["QQQ", "SPY"]}
    S = lambda lst: stat([x["res"] for x in lst])
    for st in "ABC":
        print(f"== 17 · Volume profile outside session opens, {NAMES[st]}")
        base = {bp: run(data, st, bp) for bp in (0.0, 0.4, 0.6)}
        for bp, tr in base.items():
            print(f"  costs {bp} bp: {fmt(S(tr))}")
        tr = base[0.6]
        if len(tr) >= 8:
            print(f"  cost of 1 bp in R: median {np.median([x['c1'] for x in tr]):.2f}R")
            for sess in ["Asia", "London", "New York"]:
                print(f"    {sess:<9} {fmt(S([x for x in tr if session_of(x['min']) == sess]))}")
            rnd = random_direction(data, tr)
            a = S(tr)["avgR"]
            print(f"  random direction: median {rnd[len(rnd) // 2]:+.2f}R, 95% {rnd[int(len(rnd) * 0.95)]:+.2f}R → "
                  f"random is no worse than the model in {sum(x >= a for x in rnd) / len(rnd):.0%}")
        print(f"  {'CONTROL: no first-hour block':<40} {fmt(S(run(data, st, block=False)))}")
        for nm, kw in [("Value Area 60%", dict(va=0.6)), ("Value Area 80%", dict(va=0.8)), ("4 bp bin", dict(bin_bp=4.0)),
                       ("stop ×2", dict(stop_k={"A": 0.5, "B": 0.2, "C": 0.5}[st])), ("stop ×0.5", dict(stop_k={"A": 0.125, "B": 0.05, "C": 0.125}[st]))]:
            print(f"  {nm:<40} {fmt(S(run(data, st, **kw)))}")
        print()
