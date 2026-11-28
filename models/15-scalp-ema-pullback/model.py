"""
15 · Scalping: EMA pullback with the trend.   Run:  python models/15-scalp-ema-pullback/model.py

Trend on 5m: EMA20 above EMA50 (on closed 5m candles) → longs only, below → shorts only.
Entry on 1m: the previous minute touched the 1m EMA20, the current one closed beyond the previous high (low) and on the
trend side of EMA20 → entry at the close. Stop beyond the two pullback candles' extreme − 0.1 ATR, target 1.5R, exit after 30 minutes,
signals 9:45 to 15:30 NY. Common scalping rules — qm/scalp.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402

from qm.scalp import ema, load, report  # noqa: E402


def trend_5m(D):
    """Trend on closed 5m candles built from 1m bars: +1 / −1 / 0 for every minute (no lookahead)."""
    t, c = D["t"], D["c"]
    bucket = t // 300_000
    closes, idx = [], []                                      # close of each 5m candle and the minute it became known
    for i in range(1, len(t)):
        if bucket[i] != bucket[i - 1]:
            closes.append(c[i - 1]); idx.append(i)            # the 5m candle closed — known from minute i
    e20, e50 = ema(np.array(closes), 20), ema(np.array(closes), 50)
    tr = np.zeros(len(t))
    for n, i in enumerate(idx):
        if n >= 50:
            tr[i:] = 1 if e20[n] > e50[n] else -1
    return tr


def signals(D, n_ema=20, T=1.5, max_bars=30):
    if "_tr" not in D:
        D["_tr"] = trend_5m(D)
    tr, h, l, c, atr, mins = D["_tr"], D["h"], D["l"], D["c"], D["atr"], D["min"]
    e = ema(c, n_ema)
    out = []
    for i in range(2, len(c)):
        if not 585 <= mins[i] <= 930 or np.isnan(atr[i]) or tr[i] == 0:
            continue
        if tr[i] > 0 and l[i - 1] <= e[i - 1] and c[i] > h[i - 1] and c[i] > e[i]:
            stop = min(l[i - 1], l[i]) - 0.1 * atr[i]
            out.append(dict(i=i, dir=1, stop=stop, target=c[i] + T * (c[i] - stop), max_bars=max_bars))
        elif tr[i] < 0 and h[i - 1] >= e[i - 1] and c[i] < l[i - 1] and c[i] < e[i]:
            stop = max(h[i - 1], h[i]) + 0.1 * atr[i]
            out.append(dict(i=i, dir=-1, stop=stop, target=c[i] - T * (stop - c[i]), max_bars=max_bars))
    return out


if __name__ == "__main__":
    data = {s: load(s) for s in ["QQQ", "SPY"]}
    report("15 · EMA20 pullback with the 5m trend (NQ/ES, 1m)", data, signals,
           [("EMA9 instead of EMA20", lambda D: signals(D, n_ema=9)),
            ("EMA50", lambda D: signals(D, n_ema=50)),
            ("target 2R (base 1.5R)", lambda D: signals(D, T=2.0)),
            ("exit after 15 min (base 30)", lambda D: signals(D, max_bars=15))])
