"""
qm.binance_universe — every Binance USDT perp (including delisted ones — no survivorship bias).

    symbols()        all symbols with history on data.binance.vision
    daily()          daily candles of every perp since 2021 → data-cache/bnu_1d.pkl (sym, t, o, h, l, c, v, qv)
    funding()        funding history of every perp → data-cache/bnu_funding.pkl (sym, t, rate)
    metrics(sym)     open interest and ratios every 5 minutes (BTC/ETH/SOL) → data-cache/bnu_metrics_{sym}.pkl
Download:  python -m qm.binance_universe
"""
import io
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data-cache"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
DATA = "https://data.binance.vision/"
START = "2021-01"
STABLE = {"USDC", "BUSD", "TUSD", "FDUSD", "DAI", "USDP", "EUR", "GBP", "AEUR", "USDE", "XUSD", "BFUSD", "RLUSD", "USD1"}


def _get(url, tries=4):
    for i in range(tries):
        try:
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) == 404:
                return None
            if i == tries - 1:
                return None
    return None


def _list(prefix, delimiter=None):
    out, marker = [], ""
    while True:
        url = f"{S3}?prefix={prefix}" + (f"&delimiter={delimiter}" if delimiter else "") + (f"&marker={marker}" if marker else "")
        x = (_get(url) or b"").decode()
        keys = re.findall(r"<Prefix>([^<]*)</Prefix>" if delimiter else r"<Key>([^<]*)</Key>", x)
        keys = [k for k in keys if k != prefix]
        out += keys
        if "<IsTruncated>true" not in x or not keys:
            return out
        marker = re.findall(r"<NextMarker>([^<]*)</NextMarker>", x)
        marker = marker[0] if marker else keys[-1]


def symbols():
    p = CACHE / "bnu_symbols.txt"
    if p.exists():
        return p.read_text().split()
    pre = _list("data/futures/um/monthly/klines/", "/")
    syms = sorted({k.rstrip("/").split("/")[-1] for k in pre})
    syms = [s for s in syms if s.isascii() and s.isalnum() and s.endswith("USDT") and s[:-4] not in STABLE]
    p.write_text("\n".join(syms))
    return syms


def _csv(blob):
    z = zipfile.ZipFile(io.BytesIO(blob))
    raw = z.read(z.namelist()[0])
    head = raw[:100].decode(errors="ignore")
    return pd.read_csv(io.BytesIO(raw), header=0 if not head[:1].isdigit() else None)


def _sym_files(sym, kind):
    """Zip-file keys of a symbol: kind = 'klines' (1d) or 'fundingRate'."""
    pre = f"data/futures/um/monthly/klines/{sym}/1d/" if kind == "klines" else f"data/futures/um/monthly/fundingRate/{sym}/"
    return [k for k in _list(pre) if k.endswith(".zip") and k[-11:-4] >= START]


def _one(sym, kind):
    parts = []
    for k in _sym_files(sym, kind):
        blob = _get(DATA + k)
        if not blob:
            continue
        df = _csv(blob)
        if kind == "klines":
            df = df.iloc[:, [0, 1, 2, 3, 4, 5, 7]]
            df.columns = ["t", "o", "h", "l", "c", "v", "qv"]
        else:
            df = df.iloc[:, [0, 2]]
            df.columns = ["t", "rate"]
        df.insert(0, "sym", sym[:-4])
        parts.append(df)
    if kind == "klines":                       # current month — daily files
        d = date.today().replace(day=1)
        while d < date.today():
            blob = _get(f"{DATA}data/futures/um/daily/klines/{sym}/1d/{sym}-1d-{d.isoformat()}.zip")
            if blob:
                df = _csv(blob).iloc[:, [0, 1, 2, 3, 4, 5, 7]]
                df.columns = ["t", "o", "h", "l", "c", "v", "qv"]
                df.insert(0, "sym", sym[:-4])
                parts.append(df)
            d += timedelta(days=1)
    return pd.concat(parts) if parts else None


def _all(kind, name):
    p = CACHE / name
    if p.exists():
        return pd.read_pickle(p)
    syms = symbols()
    parts = []
    with ThreadPoolExecutor(16) as ex:
        for i, df in enumerate(ex.map(lambda s: _one(s, kind), syms)):
            if df is not None:
                parts.append(df)
            if i % 50 == 0:
                print(f"  {kind}: {i}/{len(syms)}", flush=True)
    df = pd.concat(parts, ignore_index=True)
    for c in df.columns[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna().drop_duplicates(["sym", "t"]).sort_values(["sym", "t"]).reset_index(drop=True)
    df.to_pickle(p)
    return df


def daily():
    return _all("klines", "bnu_1d.pkl")


def funding():
    return _all("fundingRate", "bnu_funding.pkl")


def metrics(sym, start="2021-06-01"):
    p = CACHE / f"bnu_metrics_{sym}.pkl"
    if p.exists():
        df = pd.read_pickle(p)
        if df.t.max() < 10**11:                 # old cache: seconds → milliseconds
            df["t"] = df.t * 1000
            df.to_pickle(p)
        return df
    days, d = [], date.fromisoformat(start)
    while d < date.today():
        days.append(d.isoformat()); d += timedelta(days=1)
    pair = f"{sym}USDT"

    def one(x):
        blob = _get(f"{DATA}data/futures/um/daily/metrics/{pair}/{pair}-metrics-{x}.zip")
        return _csv(blob) if blob else None
    with ThreadPoolExecutor(16) as ex:
        parts = [df for df in ex.map(one, days) if df is not None]
    df = pd.concat(parts, ignore_index=True)
    df["t"] = (pd.to_datetime(df["create_time"], utc=True) - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
    df = df[["t", "sum_open_interest", "sum_open_interest_value", "sum_taker_long_short_vol_ratio"]].drop_duplicates("t").sort_values("t")
    df.to_pickle(p)
    return df


if __name__ == "__main__":
    print(f"symbols: {len(symbols())}", flush=True)
    for s in ("BTC", "ETH", "SOL"):
        print(s, len(metrics(s)), flush=True)
    print("daily candles:", len(daily()), flush=True)
    print("funding:", len(funding()), flush=True)
