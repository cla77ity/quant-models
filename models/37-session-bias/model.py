"""
37 · Biases without a model: what is known before 9:30 NY and how the session went. NQ and ES, 1m Dukascopy, 2023–2026.
Run:  python models/37-session-bias/model.py

A bias uses data up to 9:29 NY (closed candles of its timeframe only), ±1 or 0 (no bias):
    4H / 1D / 1H / 15M — timeframe structure: the last swing broken by a close (2+2 fractal) up → +1, down → −1;
    anti-4H — minus the 4H bias;
    day reversal — against yesterday's regular session (yesterday RTH 9:30–16:00 rose → today −1);
    reversal after sweep — overnight (16:00–9:29) the PDL was swept and price was back above by 9:29 → +1; PDH swept and back below → −1;
    VP close — yesterday's RTH close above yesterday's POC → +1, below → −1;
    VP open — the 9:29 price above yesterday's POC → +1, below → −1;
    always long — control: the market rose overall, so any bullish bias looks better than it is.
How the session went (everything from the 9:29 price):
    AM — move until 11:00 in the bias direction (bp), share of days in the bias direction, t by day, Sharpe;
    day — the same until 16:00;
    AM skew — (favourable move to the high − adverse move to the low) over 9:30–11:00, bp: above zero = in the morning price
    travels further with the bias than against it (useful for intraday entries);
    long / short — the mean AM move separately on up-bias and down-bias days.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


m20 = _load("m20_for_37", "models/20-ict-ote-ny/model.py")
m19 = m20.m19
STEP = {"NQ": 5.0, "ES": 1.0}


def days(sym):
    p = ROOT / "data-cache" / f"bias37_{sym}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    D = duka.load(sym)
    W = m19.world(D, 1)
    o, h, l, c, v, mins, dates, t = W["o"], W["h"], W["l"], W["c"], W["v"], W["min"], W["date"], W["t"]
    H = {k: m20.htf(W, n) for k, n in (("15M", 15), ("1H", 60), ("4H", 240), ("1D", 1440))}
    opens = np.flatnonzero(mins == 570)
    rows, prev = [], None
    for i0 in opens:
        pre = i0 - 1
        if pre < 0 or mins[pre] != 569:
            continue
        i_am = i0 + 89
        i_day = i0 + 389
        if i_day >= len(c) or mins[i_am] != 659 or mins[i_day] != 959:
            prev = None
            continue
        rth = slice(i0, i_day + 1)
        tp = (h[rth] + l[rth] + c[rth]) / 3
        b = np.floor(tp / STEP[sym]).astype(np.int64)
        u, inv = np.unique(b, return_inverse=True)
        vol = np.bincount(inv, v[rth]) if v[rth].sum() > 0 else np.bincount(inv)
        poc = (u[np.argmax(vol)] + 0.5) * STEP[sym]
        cur = dict(open=o[i0], close=c[i_day], hi=h[rth].max(), lo=l[rth].min(), poc=poc, end=i_day)
        if prev is not None and i0 - prev["end"] < 4 * 1440:
            P0 = c[pre]
            bias = {}
            for k, Hd in H.items():
                kb = Hd["B"]["closed"][pre]
                bias[k] = int(Hd["trend"][kb]) if kb >= 3 else 0
            bias["anti-4H"] = -bias["4H"]
            bias["day reversal"] = -int(np.sign(prev["close"] - prev["open"]))
            on = slice(prev["end"] + 1, i0)
            sw_lo = l[on].min() < prev["lo"] and P0 > prev["lo"]
            sw_hi = h[on].max() > prev["hi"] and P0 < prev["hi"]
            bias["reversal after sweep"] = 1 if sw_lo and not sw_hi else -1 if sw_hi and not sw_lo else 0
            bias["VP close"] = 1 if prev["close"] > prev["poc"] else -1 if prev["close"] < prev["poc"] else 0
            bias["VP open"] = 1 if P0 > prev["poc"] else -1 if P0 < prev["poc"] else 0
            bias["always long"] = 1
            am = slice(i0, i_am + 1)
            rows.append(dict(sym=sym, t=int(t[i0]), date=dates[i0], P0=P0,
                             am=(c[i_am] / P0 - 1) * 1e4, day=(c[i_day] / P0 - 1) * 1e4,
                             up=(h[am].max() / P0 - 1) * 1e4, dn=(1 - l[am].min() / P0) * 1e4, **bias))
        prev = cur
    df = pd.DataFrame(rows)
    df.to_pickle(p)
    return df


BIASES = ["4H", "1D", "1H", "15M", "anti-4H", "day reversal", "reversal after sweep", "VP close", "VP open", "always long"]


def line(df, b):
    q = df[df[b] != 0]
    if len(q) < 20:
        return f"  {b:<22} n={len(q):>4}  —"
    s = q[b].to_numpy()
    am, day = s * q.am.to_numpy(), s * q.day.to_numpy()
    fav = np.where(s > 0, q.up, q.dn); adv = np.where(s > 0, q.dn, q.up)
    tt = lambda x: x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    sh = day.mean() / day.std() * np.sqrt(252)
    L, S = q[q[b] > 0], q[q[b] < 0]
    return (f"  {b:<22} {len(q) / len(df):4.0%} days | AM {am.mean():+6.1f} bp (t {tt(am):+.1f}) with bias {np.mean(am > 0):.0%} | "
            f"day {day.mean():+6.1f} (t {tt(day):+.1f}) {np.mean(day > 0):.0%} Sharpe {sh:+.2f} | AM skew {np.mean(fav - adv):+6.1f} | "
            f"long days {L.am.mean() if len(L) else np.nan:+5.1f} (n {len(L)}) short days {-S.am.mean() if len(S) else np.nan:+5.1f} (n {len(S)})")


if __name__ == "__main__":
    D = pd.concat([days(s) for s in ("NQ", "ES")])
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    for per, mk in (("2025–26", D.t >= SP), ("full history 2023–26", D.t > 0)):
        for sym in ("NQ", "ES"):
            q = D[mk & (D.sym == sym)]
            print(f"\n== {sym} · {per} · {len(q)} days · mean move: AM {q.am.abs().mean():.0f} bp, day {q.day.abs().mean():.0f} bp")
            for b in BIASES:
                print(line(q, b))
    q = D[D.t >= SP]
    print("\n== Agreement of the 4H and 1D biases (2025–26, NQ+ES): when both point the same way")
    both = q[(q["4H"] == q["1D"]) & (q["4H"] != 0)].assign(**{"4H+1D": lambda x: x["4H"]})
    print(line(both.assign(**{"4H+1D": both["4H"]}), "4H+1D"))
    print("\n== Correlation between biases (2025–26)")
    print(q[BIASES[:-1]].corr().round(2).to_string())
