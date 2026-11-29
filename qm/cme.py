"""qm.cme — CME Globex NQ / ES futures 1m bars from Databento (GLBX.MDP3, ohlcv-1m, volume-rolled front month `.v.0`).

    load("NQ")            → the same dict as qm.duka.load: sym, t (ms), o, h, l, c, v, date, min (NY), atr, plus `roll`
    resample(D, minutes)  → higher-timeframe candles (5, 15, 60, 240 ...) on the New York clock

Raw files: data-cache/databento/{SYM}_v0_ohlcv1m_*.dbn.zst (download needs DATABENTO_API_KEY, see download()).
Continuous series are back-adjusted by ratio at each roll: older prices are multiplied by the new contract's first open over
the old contract's last close, so trends, levels and percentage moves do not jump at rolls (2017–2026, 39 rolls). `roll` marks
the first minute of every new contract. Volume is real exchange volume.
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .duka import as_D
from .ote import bars

CACHE = Path(__file__).resolve().parents[1] / "data-cache"
RAW = CACHE / "databento"


def download(sym, start="2023-01-01", end=None):
    """Download 1m bars (costs Databento credit: ~$5 per symbol for 2023–2026). Check the cost first."""
    import databento as db
    end = end or pd.Timestamp.utcnow().strftime("%Y-%m-%d")
    c = db.Historical(os.environ["DATABENTO_API_KEY"])
    kw = dict(dataset="GLBX.MDP3", symbols=[f"{sym}.v.0"], stype_in="continuous", schema="ohlcv-1m", start=start, end=end)
    print(f"  Databento {sym} {start}…{end}: ${c.metadata.get_cost(**kw):.2f}")
    p = RAW / f"{sym}_v0_ohlcv1m_{start[:4]}_{end[:4]}.dbn.zst"
    RAW.mkdir(parents=True, exist_ok=True)
    c.timeseries.get_range(**kw, path=str(p))
    return p


TRADES = RAW / "trades"
WINDOW = ("09:30", 90)                      # NY start, minutes


def download_trades(sym, start, end, workers=6):
    """Tick-by-tick trades with the aggressor side for the NY window of every weekday → TRADES/{sym}/{day}.dbn.zst."""
    import concurrent.futures as cf
    import databento as db
    c = db.Historical(os.environ["DATABENTO_API_KEY"])
    out = TRADES / sym
    out.mkdir(parents=True, exist_ok=True)

    def one(d):
        p = out / f"{d.date()}.dbn.zst"
        if p.exists():
            return 0
        a = pd.Timestamp(f"{d.date()} {WINDOW[0]}", tz="America/New_York").tz_convert("UTC")
        b = a + pd.Timedelta(minutes=WINDOW[1])
        try:
            c.timeseries.get_range(dataset="GLBX.MDP3", symbols=[f"{sym}.v.0"], stype_in="continuous", schema="trades",
                                   start=a.isoformat(), end=b.isoformat(), path=str(p))
        except Exception as e:                                     # holidays: no data
            print(f"  {d.date()}: {str(e)[:80]}")
            return 0
        return 1

    with cf.ThreadPoolExecutor(workers) as ex:
        n = sum(ex.map(one, pd.bdate_range(start, end)))
    print(f"  {sym} trades: {n} new days")


TICK = {"NQ": 0.25, "ES": 0.25}


def orderflow(sym):
    """Per-minute order flow from the trade tape (NY window only, 2026+):
        m_t, buy, sell, delta, n        — minute open (ms), aggressive buy / sell volume, delta = buy − sell, trade count
        f_min, f_px, f_buy, f_sell      — footprint: minute index into m_t, price level (1 tick), buys / sells at that level
    Databento `side`: B = buy aggressor, A = sell aggressor. Cached as data-cache/CME_OF_{sym}.npz."""
    out = CACHE / f"CME_OF_{sym}.npz"
    files = sorted((TRADES / sym).glob("*.dbn.zst"))
    if out.exists() and files and out.stat().st_mtime >= max(f.stat().st_mtime for f in files):
        return dict(np.load(out))
    import databento as db
    parts = []
    for f in files:
        if f.stat().st_size < 200:
            continue
        d = db.DBNStore.from_file(f).to_df()
        if len(d):
            parts.append(pd.DataFrame(dict(t=d.index.view("int64") // 10**6, px=d.price.to_numpy(float),
                                           q=d["size"].to_numpy(float), s=d.side.to_numpy())))
    T = pd.concat(parts, ignore_index=True)
    T = T[T.s.isin(["A", "B"])]
    T["m"] = (T.t // 60_000) * 60_000
    T["b"] = np.where(T.s == "B", T.q, 0.0)
    T["a"] = np.where(T.s == "A", T.q, 0.0)
    M = T.groupby("m").agg(buy=("b", "sum"), sell=("a", "sum"), n=("q", "size"))
    F = T.groupby(["m", "px"]).agg(fb=("b", "sum"), fs=("a", "sum")).reset_index()
    res = dict(m_t=M.index.to_numpy(np.int64), buy=M.buy.to_numpy(), sell=M.sell.to_numpy(), delta=(M.buy - M.sell).to_numpy(),
               n=M.n.to_numpy(), f_min=np.searchsorted(M.index.to_numpy(np.int64), F.m.to_numpy(np.int64)),
               f_px=F.px.to_numpy(), f_buy=F.fb.to_numpy(), f_sell=F.fs.to_numpy())
    np.savez_compressed(out, **res)
    return res


def raw(sym):
    """N×7 array: t (ms), o, h, l, c, v, instrument_id — cached as data-cache/CME_{sym}_1m.npz."""
    out = CACHE / f"CME_{sym}_1m.npz"
    files = sorted(RAW.glob(f"{sym}_v0_ohlcv1m_*.dbn.zst"))
    if out.exists() and all(out.stat().st_mtime >= f.stat().st_mtime for f in files):
        return np.load(out)["a"]
    import databento as db
    df = pd.concat([db.DBNStore.from_file(f).to_df() for f in files])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    a = np.column_stack([df.index.view("int64") // 10**6, df.open, df.high, df.low, df.close, df.volume, df.instrument_id]).astype(float)
    np.savez_compressed(out, a=a)
    return a


def load(sym, adjust=True):
    a = raw(sym)
    px = a[:, 1:5].copy()
    iid = a[:, 6]
    roll = np.concatenate([[False], iid[1:] != iid[:-1]])
    if adjust:
        r = np.where(roll, a[:, 1] / np.roll(a[:, 4], 1), 1.0)          # new contract open / old contract close
        f = np.cumprod(r[::-1])[::-1] / r                               # product of all later ratios
        px *= f[:, None]
    D = as_D(sym, np.column_stack([a[:, 0], px, a[:, 5]]))
    D["roll"] = roll
    # real minute delta where the trade tape exists (NaN elsewhere): models use it instead of the close-location proxy
    D["delta"] = np.full(len(a), np.nan)
    if (TRADES / sym).exists() and any((TRADES / sym).glob("*.dbn.zst")):
        of = orderflow(sym)
        k = np.searchsorted(D["t"], of["m_t"])
        ok = (k < len(D["t"])) & (D["t"][np.minimum(k, len(D["t"]) - 1)] == of["m_t"])
        D["delta"][k[ok]] = of["delta"][ok]
    return D


def resample(D, minutes):
    """Candles of `minutes` minutes (NY clock) as a DataFrame: open time, o, h, l, c, v."""
    B = bars(D, minutes)
    first = np.concatenate([[0], B["last"][:-1] + 1])
    v = np.add.reduceat(D["v"], first)
    t = pd.to_datetime(D["t"][first], unit="ms", utc=True).tz_convert("America/New_York")
    return pd.DataFrame(dict(o=B["o"], h=B["h"], l=B["l"], c=B["c"], v=v), index=t)
