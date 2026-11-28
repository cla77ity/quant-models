"""
04 · RBV on NQ/ES Dukascopy 2023–2026 — a check on data the model never saw.   Run:  python models/04-rb-video/duka_check.py

The model was designed and tuned on Binance QQQ/SPY perps (available only since 06.04.2026). Same rules and same bot here,
but on Dukascopy 1m bars (NAS100 ≈ NQ, US500 ≈ ES) aggregated into 5m/15m:
  1) cross-check: 06.04–10.11.2026 on Dukascopy vs the perps — the model should behave similarly;
  2) out of sample: 2023-01 … 2026-04-05 — the rules never saw this data;
  3) random entries on the same out-of-sample stretch.
Caveat: Dukascopy volume is tick volume (synthetic), while the engine uses a volume z-score for context zones.
"""
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm.duka import dukascopy  # noqa: E402
from qm.intraday import klines  # noqa: E402
from qm.setups import RBVid, bot, drive, fmt, pick, random_baseline, stat  # noqa: E402

PERP0 = 1775433600000            # 2026-04-06 00:00 UTC — start of QQQ/SPY perp history on Binance


def bars(a, minutes):
    """1m bars N×6 (t o h l c v) → candles of `minutes` minutes, aligned to UTC."""
    step = minutes * 60_000
    key = a[:, 0].astype(np.int64) // step
    cut = np.flatnonzero(np.diff(key)) + 1
    idx = np.concatenate([[0], cut]); end = np.concatenate([cut, [len(a)]])
    return {"t": key[idx] * step, "o": a[idx, 1], "h": np.maximum.reduceat(a[:, 2], idx), "l": np.minimum.reduceat(a[:, 3], idx),
            "c": a[end - 1, 4], "v": np.add.reduceat(a[:, 5], idx)}


def sl(k, t0, t1):
    m = (k["t"] >= t0) & (k["t"] < t1)
    return {x: v[m] for x, v in k.items()}


def run(data):
    out = []
    for sym, (k15, k5) in data.items():
        st = RBVid(k15, k5)
        drive(k15, k5, [st])
        for s in st.out:
            s["sym"] = sym
        out += st.out
    return out


S = lambda lst: stat([x["res"] for x in lst])

if __name__ == "__main__":
    duka = {}
    for sym in ["NQ", "ES"]:
        a = dukascopy(sym)
        duka[sym] = (bars(a, 15), bars(a, 5))
    perp_end = int(klines("QQQ", "5m")["t"][-1])

    sig = run(duka)
    B = bot(pick(sig))
    yr = lambda y: [x for x in B if dt.datetime.fromtimestamp(x["fillT"] / 1000, dt.timezone.utc).year == y]
    oos = [x for x in B if x["fillT"] < PERP0]
    same = [x for x in B if PERP0 <= x["fillT"] <= perp_end]

    print("== RBV on NQ/ES Dukascopy (same bot: trend + ≤3 a day + stop after 2 losses, 5R, BE after the internal high)")
    for name, lst in [("full period 2023–2026", B), ("  2023", yr(2023)), ("  2024", yr(2024)), ("  2025", yr(2025)), ("  2026", yr(2026)),
                      ("OUT OF SAMPLE: 2023-01 … 2026-04-05", oos), ("    NQ", [x for x in oos if x["sym"] == "NQ"]), ("    ES", [x for x in oos if x["sym"] == "ES"]),
                      ("cross-check: perp window 06.04–10.11.2026", same), ("all filled, no filters (out of sample)", [x for x in pick(sig) if x["fillT"] < PERP0])]:
        print(f"  {name:<44} {fmt(S(lst))}")

    perp = {s: (klines(p, "15m"), klines(p, "5m")) for s, p in [("QQQ", "QQQ"), ("SPY", "SPY")]}
    print(f"  {'for comparison — QQQ/SPY perps (as in README)':<44} {fmt(S(bot(pick(run(perp)))))}")

    if oos:
        win = {s: (sl(k15, 0, PERP0), sl(k5, 0, PERP0)) for s, (k15, k5) in duka.items()}
        a = S(oos)["avgR"]
        rnd = random_baseline(win, oos, 300)
        p_beat = sum(x >= a for x in rnd) / len(rnd)
        print(f"\n  random entries out of sample (300): 5/50/95% = {rnd[15]:+.2f} / {rnd[150]:+.2f} / {rnd[285]:+.2f}R → random is no worse than the model in {p_beat:.0%}")
