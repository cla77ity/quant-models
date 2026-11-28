"""
42 · Model 41 scalp (VWAP + 4-day value-area context) on BTC and ETH, Binance USDT-M 1m, 2023–2026.
Run:  python models/42-orochi-vwap-btc/model.py

Port to crypto (no session close):
    session = UTC day 00:00–24:00, VWAP and ±1σ/±2σ bands from 00:00 UTC (daily VWAP);
    context = price at the start of the entry window vs the 4-day composite (4 prior UTC days combined, VA 70%);
    entry windows: "NY" 13:30–19:00 UTC (exit by 21:00) and "day" 02:00–21:00 UTC (exit by 23:30).
Setups and management as in 41:
    O1 rotation from ±1σ → TP1 VWAP 50% + break-even, TP2 the opposite band;
    O2 trend (two 5m closes beyond +1σ) → pullback to +1σ, target +2σ, at least 1.5R.
Stop beyond the signal-minute extreme −0.1 ATR(1m), at least 0.1% of price (crypto is noisier).
Delta here is REAL: Binance candles carry taker-buy volume → delta = 2·buy − total.
Round-trip costs: "taker" 9 bp (0.045% × 2, Hyperliquid/Binance base tier) and "maker entry" 6 bp (0.015% limit + 0.045% taker
exit). R is also shown before costs, to make the fee drag visible.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm.ict import atr14  # noqa: E402

CACHE = ROOT / "data-cache"
STEP = {"BTC": 25.0, "ETH": 1.0}
MINSTOP = float(__import__("os").environ.get("MINSTOP", "1e-3"))
WINS = {"NY": (810, 1140, 1260), "day": (120, 1260, 1410)}   # entry start, entry end, exit (UTC minutes)


def simx(h, l, c, i, d, e, stop, exits, end):
    R = (e - stop) * d
    left, res, k_ex, st = 1.0, 0.0, 0, stop
    for k in range(i + 1, end + 1):
        if (l[k] <= st) if d > 0 else (h[k] >= st):
            return res + left * (st - e) * d / R, k
        while k_ex < len(exits) and ((h[k] >= exits[k_ex][0]) if d > 0 else (l[k] <= exits[k_ex][0])):
            frac = 1.0 if k_ex == len(exits) - 1 else exits[k_ex][1]
            part = min(left, frac)
            res += part * (exits[k_ex][0] - e) * d / R
            left -= part; k_ex += 1
            if len(exits) > 1:
                st = e
            if left <= 1e-9:
                return res, k
    return res + left * (c[end] - e) * d / R, end


def va_of(tp, vv, step):
    b = np.floor(tp / step).astype(np.int64); u, inv = np.unique(b, return_inverse=True)
    vol = np.bincount(inv, vv); order = np.argsort(-vol); cum = np.cumsum(vol[order]) / vol.sum()
    va = u[order[: np.searchsorted(cum, .7) + 1]]
    return va.min() * step, (va.max() + 1) * step


def run(sym):
    a = np.load(CACHE / f"BN_{sym}_1m.npz")["a"]
    t = a[:, 0].astype(np.int64); h, l, c, v = a[:, 2], a[:, 3], a[:, 4], a[:, 5]
    delta = 2 * a[:, 6] - v
    atr = np.array([np.nan if x is None else x for x in atr14(h, l, c)])
    mins = (t // 60000) % 1440
    rows, hist = [], []
    for i0 in np.flatnonzero(mins == 0):
        end = i0 + 1439
        if end >= len(c) or t[end] - t[i0] != 1439 * 60000:
            hist = []; continue
        s = slice(i0, end + 1)
        tp = (h[s] + l[s] + c[s]) / 3; vv = np.maximum(v[s], 1e-9)
        if len(hist) == 4:
            cval, cvah = va_of(np.concatenate([x[0] for x in hist]), np.concatenate([x[1] for x in hist]), STEP[sym])
            cv = np.cumsum(vv); vw = np.cumsum(tp * vv) / cv
            sd = np.sqrt(np.maximum(np.cumsum(tp * tp * vv) / cv - vw * vw, 0))
            day = int(t[i0] // 86_400_000)
            for wname, (w0, w1, wx) in WINS.items():
                p0 = c[i0 + w0]
                bg = 1 if p0 > cvah else (-1 if p0 < cval else 0)
                busy, state = {}, 0
                for j in range(9, w1):
                    k = i0 + j
                    if j % 5 == 4:
                        aa = j - 5
                        up = c[i0 + aa] > vw[aa] + sd[aa] and c[k] > vw[j] + sd[j]
                        dn = c[i0 + aa] < vw[aa] - sd[aa] and c[k] < vw[j] - sd[j]
                        ins = abs(c[i0 + aa] - vw[aa]) <= sd[aa] and abs(c[k] - vw[j]) <= sd[j]
                        state = 1 if up else (-1 if dn else (0 if ins else state))
                    if j < w0:
                        continue
                    A = atr[k]
                    if not np.isfinite(A) or A <= 0 or sd[j] <= 0:
                        continue
                    lo1, hi1, lo2, hi2 = vw[j] - sd[j], vw[j] + sd[j], vw[j] - 2 * sd[j], vw[j] + 2 * sd[j]

                    def add(name, d, stop, exits):
                        if busy.get(name, -1) >= k:
                            return
                        e = c[k]; R = (e - stop) * d
                        if R < MINSTOP * e or (exits[0][0] - e) * d <= 0:
                            return
                        r, kx = simx(h, l, c, k, d, e, stop, exits, i0 + wx)
                        busy[name] = kx
                        rows.append(dict(sym=sym, win=wname, t=int(t[k]), day=day, strat=name, side=d, r0=r, Rbp=R / e * 1e4,
                                         dpos=bool(delta[k] * d > 0),
                                         fon=("with context" if bg == d else ("against context" if bg == -d else "context rotation"))))
                    if state == 0:
                        if l[k] <= lo1 < c[k] < vw[j]:
                            add("O1", 1, l[k] - .1 * A, [(vw[j], .5), (hi1, 1)])
                        if h[k] >= hi1 > c[k] > vw[j]:
                            add("O1", -1, h[k] + .1 * A, [(vw[j], .5), (lo1, 1)])
                    elif state == 1 and l[k] <= hi1 < c[k]:
                        st = l[k] - .1 * A; add("O2", 1, st, [(max(hi2, c[k] + 1.5 * (c[k] - st)), 1)])
                    elif state == -1 and h[k] >= lo1 > c[k]:
                        st = h[k] + .1 * A; add("O2", -1, st, [(min(lo2, c[k] - 1.5 * (st - c[k])), 1)])
        hist.append((tp, vv)); hist = hist[-4:]
    return pd.DataFrame(rows)


def st(q, col):
    if len(q) < 25:
        return f"n={len(q):>4}  few"
    g = q.groupby(["sym", "day"])[col].sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0
    return f"n={len(q):>4} {q[col].mean():+.2f}R (t {t:+.1f}) win {np.mean(q[col] > 0):.0%}"


if __name__ == "__main__":
    p = CACHE / f"m42_trades_{MINSTOP:g}.pkl"
    T = pd.read_pickle(p) if p.exists() else pd.concat([run(s) for s in ("BTC", "ETH")])
    T.to_pickle(p)
    T["r9"] = T.r0 - 9 / T.Rbp
    T["r6"] = T.r0 - 6 / T.Rbp
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    for s_, nm in (("O1", "rotation from ±1σ"), ("O2", "trend: pullback to the flipped ±1σ → ±2σ")):
        for w in WINS:
            q0 = T[(T.strat == s_) & (T.win == w)]
            yrs = (q0.t.max() - q0.t.min()) / 864e5 / 365
            print(f"\n== {s_} {nm} · window {w} · {len(q0) / yrs / 52 / 2:.1f}/wk per coin · median stop {q0.Rbp.median():.0f} bp")
            for lab, mk in (("all", q0.r0 == q0.r0), ("with 4d context", q0.fon == "with context"), ("with context + delta", (q0.fon == "with context") & q0.dpos),
                            ("context rotation", q0.fon == "context rotation")):
                for per, pm in (("2023–24", q0.t < SP), ("2025–26", q0.t >= SP)):
                    q = q0[mk & pm]
                    print(f"  {lab:<17} {per}  before costs {st(q, 'r0')} | maker {q.r6.mean():+.2f}R | taker {q.r9.mean():+.2f}R"
                          f"  · BTC {q[q.sym == 'BTC'].r0.mean():+.2f} ETH {q[q.sym == 'ETH'].r0.mean():+.2f}")
