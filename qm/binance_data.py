"""
qm.binance_data — free historical data for Binance USDⓈ-M futures (data.binance.vision).

    klines_1m(sym)        1m bars since 2023: time, OHLC, volume and taker-buy volume →
                          minute delta = 2·buy − volume. Cache data-cache/BN_{sym}_1m.npz.
    orderflow(sym, day)   every trade of the day (aggTrades), keeping only the 13:30–18:00 CET window:
                          • minutes: OHLC, volume, buys, trade count;
                          • footprint: market sells and buys per minute and price level;
                          • "bubbles": large aggressive orders (one taker's trades within one millisecond).
                          Cache data-cache/bn_of/{sym}/{day}.npz.
    as_D(sym, a)          1m bars → dict as in qm.duka.as_D (for models 13–27).
Download:  python -m qm.binance_data 2025-12-01 2026-11-25
"""
import io
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data-cache"
BASE = "https://data.binance.vision/data/futures/um"
BIN = {"BTC": 10.0, "ETH": 0.5}                 # footprint price step, $
BUBBLE_MIN = {"BTC": 100_000, "ETH": 50_000}    # keep aggressive orders from this size, $
WIN = (13 * 60 + 30, 18 * 60)                   # trade storage window, CET minutes


def _get(url, tries=4):
    for i in range(tries):
        try:
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) == 404:
                return None
            if i == tries - 1:
                raise
    return None


def _csv(blob, **kw):
    z = zipfile.ZipFile(io.BytesIO(blob))
    raw = z.read(z.namelist()[0])
    head = raw[:200].decode(errors="ignore")
    has_header = not head[:1].isdigit()
    return pd.read_csv(io.BytesIO(raw), header=0 if has_header else None, **kw)


# ------------------------------------------------------------ 1m bars
def klines_1m(sym, start="2023-01"):
    p = CACHE / f"BN_{sym}_1m.npz"
    old = np.load(p)["a"] if p.exists() else np.zeros((0, 7))
    last = int(old[-1, 0]) if len(old) else 0
    y, m = map(int, start.split("-"))
    today = date.today()
    months, days = [], []
    while (y, m) < (today.year, today.month):
        months.append(f"{y}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    d = date(today.year, today.month, 1)
    while d < today:
        days.append(d.isoformat()); d += timedelta(days=1)
    pair = f"{sym}USDT"
    urls = [f"{BASE}/monthly/klines/{pair}/1m/{pair}-1m-{x}.zip" for x in months
            if pd.Timestamp(x + "-01").value // 10**6 + 31 * 864e5 > last]
    urls += [f"{BASE}/daily/klines/{pair}/1m/{pair}-1m-{x}.zip" for x in days]
    parts = [old]
    with ThreadPoolExecutor(6) as ex:
        for blob in ex.map(_get, urls):
            if not blob:
                continue
            df = _csv(blob)
            a = df.iloc[:, [0, 1, 2, 3, 4, 5, 9]].to_numpy(float)
            parts.append(a)
    a = np.concatenate(parts)
    a = a[np.argsort(a[:, 0], kind="stable")]
    a = a[np.concatenate([[True], np.diff(a[:, 0]) > 0])]
    np.savez_compressed(p, a=a)
    return a


def as_D(sym, a):
    from .duka import as_D as _as
    D = _as(sym, a[:, :6])
    D["bv"] = a[:, 6]                       # taker-buy volume
    D["delta"] = 2 * a[:, 6] - a[:, 5]       # minute delta
    return D


# ------------------------------------------------------------ trades → footprint and bubbles
def _process(sym, day):
    out = CACHE / "bn_of" / sym / f"{day}.npz"
    if out.exists():
        return "skip"
    blob = _get(f"{BASE}/daily/aggTrades/{sym}USDT/{sym}USDT-aggTrades-{day}.zip")
    if not blob:
        return "404"
    df = _csv(blob)
    df = df.iloc[:, [1, 2, 5, 6]]
    df.columns = ["p", "q", "t", "m"]
    t = df["t"].to_numpy(np.int64)
    loc = pd.to_datetime(t, unit="ms", utc=True).tz_convert("Europe/Berlin")
    mins = (loc.hour * 60 + loc.minute).to_numpy()
    keep = (mins >= WIN[0]) & (mins < WIN[1])
    p, q, t = df["p"].to_numpy(float)[keep], df["q"].to_numpy(float)[keep], t[keep]
    sell = df["m"].astype(str).str.lower().eq("true").to_numpy()[keep]   # buyer is the maker → the taker sold
    if not len(p):
        return "empty"
    mt = (t // 60000) * 60000
    um, mi = np.unique(mt, return_inverse=True)
    n = len(um)
    o = np.full(n, np.nan); c = np.full(n, np.nan)
    first = np.full(n, len(p)); lastk = np.full(n, -1)
    idx = np.arange(len(p))
    np.minimum.at(first, mi, idx); np.maximum.at(lastk, mi, idx)
    o, c = p[first], p[lastk]
    h = np.full(n, -np.inf); l = np.full(n, np.inf)
    np.maximum.at(h, mi, p); np.minimum.at(l, mi, p)
    v = np.bincount(mi, q, n); bv = np.bincount(mi, q * ~sell, n); nt = np.bincount(mi, None, n)
    # footprint: (minute, level) → sells, buys
    lvl = np.floor(p / BIN[sym]).astype(np.int64)
    key = mi.astype(np.int64) * 10**8 + (lvl - lvl.min())
    uk, ki = np.unique(key, return_inverse=True)
    fs = np.bincount(ki, q * sell, len(uk)); fb = np.bincount(ki, q * ~sell, len(uk))
    f_min = (uk // 10**8).astype(np.int32); f_lvl = (uk % 10**8 + lvl.min()).astype(np.int64)
    # bubbles: one taker's orders (same millisecond, same side), size ≥ threshold in $
    gk = t * 2 + sell
    ug, gi = np.unique(gk, return_inverse=True)
    gq = np.bincount(gi, q); gn = np.bincount(gi, q * p)
    gp = gn / gq
    big = gn >= BUBBLE_MIN[sym]
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, m_t=um, m=np.column_stack([o, h, l, c, v, bv, nt]),
                        f_min=f_min, f_lvl=f_lvl, f_s=fs, f_b=fb,
                        b_t=(ug[big] // 2), b_side=np.where(ug[big] % 2 == 1, -1, 1), b_p=gp[big], b_q=gq[big], b_usd=gn[big])
    return "ok"


def orderflow(sym, day):
    p = CACHE / "bn_of" / sym / f"{day}.npz"
    return dict(np.load(p)) if p.exists() else None


def download(d0, d1, syms=("BTC", "ETH"), workers=4):
    days = []
    d = date.fromisoformat(d0)
    while d <= date.fromisoformat(d1):
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += timedelta(days=1)
    jobs = [(s, x) for x in days for s in syms]
    done = 0
    with ThreadPoolExecutor(workers) as ex:
        for (s, x), r in zip(jobs, ex.map(lambda j: _process(*j), jobs)):
            done += 1
            if done % 20 == 0 or r not in ("ok", "skip"):
                print(f"  {done}/{len(jobs)} {s} {x}: {r}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    for s in ("BTC", "ETH"):
        a = klines_1m(s)
        print(f"{s} 1m bars: {len(a)}", flush=True)
    if len(sys.argv) > 2:
        download(sys.argv[1], sys.argv[2])
