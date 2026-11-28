"""
14 · Scalping: impulse minute — overreaction or continuation?   Run:  python models/14-scalp-impulse/model.py

Impulse: a minute ≥ 3 ATR(1m) with a body ≥ 70% of the candle, 9:45 to 15:30 NY.
Two opposite hypotheses (both fixed before the test):
    FADE     — the market overreacted: entry against the impulse at the close, stop beyond the candle extreme + 0.25 ATR, target 1.5R;
    FOLLOW   — the impulse continues: entry with the impulse, stop beyond the candle midpoint − 0.1 ATR, target 1.5R.
Time exit after 15 minutes. Common scalping rules — qm/scalp.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402

from qm.scalp import load, report  # noqa: E402


def signals(D, mode="fade", k=3.0, body=0.7, T=1.5, max_bars=15):
    o, h, l, c, atr, mins = D["o"], D["h"], D["l"], D["c"], D["atr"], D["min"]
    out = []
    for i in range(1, len(c)):
        a = atr[i - 1]                                         # ATR before this candle: the candle itself must not inflate the threshold
        rng = h[i] - l[i]
        if np.isnan(a) or not 585 <= mins[i] <= 930 or rng < k * a or abs(c[i] - o[i]) < body * rng:
            continue
        up = c[i] > o[i]
        if mode == "fade":
            d = -1 if up else 1
            stop = h[i] + 0.25 * a if up else l[i] - 0.25 * a
        else:
            d = 1 if up else -1
            stop = (h[i] + l[i]) / 2 - d * 0.1 * a
        R = abs(c[i] - stop)
        out.append(dict(i=i, dir=d, stop=stop, target=c[i] + d * T * R, max_bars=max_bars))
    return out


if __name__ == "__main__":
    data = {s: load(s) for s in ["QQQ", "SPY"]}
    for mode, nm in [("fade", "FADE the impulse (overreaction)"), ("follow", "FOLLOW the impulse (continuation)")]:
        report(f"14 · Impulse minute: {nm}", data, lambda D, m=mode: signals(D, m),
               [("impulse ≥ 4 ATR (base 3)", lambda D, m=mode: signals(D, m, k=4.0)),
                ("impulse ≥ 2 ATR", lambda D, m=mode: signals(D, m, k=2.0)),
                ("target 1R (base 1.5R)", lambda D, m=mode: signals(D, m, T=1.0)),
                ("exit after 30 min (base 15)", lambda D, m=mode: signals(D, m, max_bars=30))])
        print()
