"""
13 · Scalping: VWAP reversion.   Run from the repository root:  python models/13-scalp-vwap/model.py

Idea: VWAP (the session's volume-weighted average price) is the day's fair price. When price runs far
outside the VWAP ± 2σ band and then comes back inside, bet on the reversion continuing to VWAP.

Rules (fixed before the test):
    • VWAP and σ from 9:30 NY on 1m volume (σ — weighted deviation of the typical price from VWAP);
    • signals from 10:00 (VWAP needs 30 minutes to settle) to 15:30;
    • a minute closed outside the ±2σ band, the next one closed back inside → entry at its close against the excursion;
    • stop beyond the excursion extreme + 0.1 ATR(1m); target — VWAP at entry; skip if the target
      is less than 1R away; time exit after 60 minutes. Common scalping rules — qm/scalp.py.
Volume comes from the QQQ/SPY perps (NQ/ES proxy): its intraday shape resembles exchange volume, but it is an approximation.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402

from qm.scalp import load, report  # noqa: E402


def vwap_bands(D):
    """VWAP and σ from the start of each US session (9:30–16:00); NaN outside the session."""
    tp = (D["h"] + D["l"] + D["c"]) / 3
    v, mins, dates = D["v"], D["min"], D["date"]
    vw, sd = np.full(len(tp), np.nan), np.full(len(tp), np.nan)
    pv = vv = pv2 = 0.0
    day = None
    for i in range(len(tp)):
        if not 570 <= mins[i] < 960:
            continue
        if dates[i] != day:
            day, pv, vv, pv2 = dates[i], 0.0, 0.0, 0.0
        pv += tp[i] * v[i]; vv += v[i]; pv2 += tp[i] * tp[i] * v[i]
        if vv > 0:
            m = pv / vv
            vw[i], sd[i] = m, np.sqrt(max(0.0, pv2 / vv - m * m))
    return vw, sd


def signals(D, k=2.0, min_T=1.0, max_bars=60):
    vw, sd = D.setdefault("_vwap", vwap_bands(D))
    h, l, c, atr, mins = D["h"], D["l"], D["c"], D["atr"], D["min"]
    out, run_ext, run_side = [], None, 0
    for i in range(1, len(c)):
        if np.isnan(vw[i]) or np.isnan(vw[i - 1]) or sd[i] <= 0:
            run_side = 0; continue
        up, dn = vw[i] + k * sd[i], vw[i] - k * sd[i]
        side = 1 if c[i] > up else -1 if c[i] < dn else 0
        if side != 0:                                          # price outside the band: track the excursion extreme
            run_ext = (max(run_ext, h[i]) if side == 1 else min(run_ext, l[i])) if side == run_side else (h[i] if side == 1 else l[i])
            run_side = side
            continue
        if run_side != 0 and 600 <= mins[i] <= 930 and not np.isnan(atr[i]):
            d = -run_side                                      # back inside → trade against the excursion
            stop = run_ext - d * 0.1 * atr[i]
            R = abs(c[i] - stop)
            if R > 0 and (vw[i] - c[i]) * d >= min_T * R:
                out.append(dict(i=i, dir=d, stop=stop, target=vw[i], max_bars=max_bars))
        run_side = 0
    return out


if __name__ == "__main__":
    data = {s: load(s) for s in ["QQQ", "SPY"]}
    report("13 · VWAP reversion (NQ/ES, 1m)", data, signals,
           [("band ±2.5σ instead of 2σ", lambda D: signals(D, k=2.5)),
            ("band ±1.5σ", lambda D: signals(D, k=1.5)),
            ("target ≥ 0.5R away (base 1R)", lambda D: signals(D, min_T=0.5)),
            ("exit after 30 min (base 60)", lambda D: signals(D, max_bars=30))])
