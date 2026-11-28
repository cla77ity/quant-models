"""
qm.intraday — intraday data and shared tools for 5-minute models.

    klines("QQQ", "5m")            → Binance perpetual candles (QQQ/SPY = NQ/ES proxy) — numpy arrays t, o, h, l, c, v
    yahoo_intraday("QQQ", "1h")    → Yahoo hourly candles for ~2 years
    ny(t_ms)                       → New York date and minute of day (sessions, 9:30, 16:55 — all in NY time)
    trade_stats(results_in_R)      → trade summary: win rate, mean R, t, drawdown in R, period halves
    Lcg                            → deterministic random generator for reproducible random-entry tests

Cache — data-cache/.
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .data import CACHE, MAX_AGE, _get

INTRADAY_MAX_AGE = min(MAX_AGE, 12 * 3600) if MAX_AGE < 10**8 else MAX_AGE   # intraday candles stay fresh for 12 hours


def _fresh(path):
    return path.exists() and time.time() - path.stat().st_mtime < INTRADAY_MAX_AGE


def klines(sym, tf):
    """Full candle history of the SYMUSDT perpetual from Binance (backwards in pages of 1500), cached for 12 hours.
    Returns a dict of arrays: t (ms, candle open), o, h, l, c, v."""
    path = CACHE / f"{sym}_{tf}.json"
    if not _fresh(path):
        out, end = [], None
        try:
            while True:
                url = f"https://fapi.binance.com/fapi/v1/klines?symbol={sym}USDT&interval={tf}&limit=1500" + (f"&endTime={end}" if end else "")
                k = json.loads(_get(url))
                if not isinstance(k, list) or not k:
                    break
                out = k + out
                end = k[0][0] - 1
                time.sleep(0.25)
                if len(k) < 1500:
                    break
        except OSError as e:
            print(f"  (network: {e.__class__.__name__})")
        if out:
            path.write_text(json.dumps(out))
    raw = json.loads(path.read_text()) if path.exists() else []
    a = np.array([[float(x) for x in k[:6]] for k in raw]) if raw else np.zeros((0, 6))
    return {"t": a[:, 0].astype(np.int64), "o": a[:, 1], "h": a[:, 2], "l": a[:, 3], "c": a[:, 4], "v": a[:, 5]}


def yahoo_intraday(sym, interval="1h", rng="730d"):
    """Yahoo intraday candles (hourly — up to 2 years). Returns a list [t_ms, o, h, l, c]."""
    path = CACHE / f"Y_{''.join(ch for ch in sym if ch.isupper())}_{interval}.json"
    if not _fresh(path):
        try:
            j = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval={interval}&range={rng}&includePrePost=false"))["chart"]["result"][0]
            q = j["indicators"]["quote"][0]
            rows = [[t * 1000, q["open"][i], q["high"][i], q["low"][i], q["close"][i]] for i, t in enumerate(j["timestamp"])]
            rows = [r for r in rows if all(x is not None for x in r[1:])]
            path.write_text(json.dumps(rows))
            time.sleep(0.4)
        except OSError as e:
            if not path.exists():
                raise
            print(f"  (no network for {path.name}: {e.__class__.__name__} — using cache)")
    return json.loads(path.read_text())


def ny(t_ms):
    """New York time for an array of timestamps (ms): dates 'YYYY-MM-DD', minute of day (0…1439), weekday (0 = Mon)."""
    ts = pd.to_datetime(pd.Series(np.asarray(t_ms, dtype=np.int64)), unit="ms", utc=True).dt.tz_convert("America/New_York")
    return ts.dt.strftime("%Y-%m-%d").to_numpy(), (ts.dt.hour * 60 + ts.dt.minute).to_numpy(), ts.dt.dayofweek.to_numpy()


class Lcg:
    """Simple linear congruential generator, so that random-entry tests are reproducible to the last digit."""
    # Computed in float rather than integers: seed × 1103515245 deliberately loses precision as a double,
    # which keeps the sequence identical to the original implementation.
    def __init__(self, seed):
        self.s = float(seed)

    def __call__(self):
        self.s = (self.s * 1103515245.0 + 12345.0) % 2147483648.0
        return self.s / 2147483648.0


def trade_stats(r, min_n=10):
    """Summary of trade results (in R or fractions): n, % winners, mean, t, total, drawdown of the total, halves."""
    r = np.asarray(r, dtype=float)
    n = len(r)
    if n < min_n:
        return None
    m, sd = r.mean(), r.std(ddof=1)
    eq = np.cumsum(r)
    dd = (eq - np.maximum.accumulate(np.maximum(eq, 0))).min()
    half = n // 2
    return {"n": n, "win": (r > 0).mean() * 100, "avg": m, "t": m / (sd / np.sqrt(n)) if sd else 0.0, "sum": eq[-1], "dd": min(dd, 0.0),
            "first": r[:half].mean(), "second": r[half:].mean(), "sd": sd}
