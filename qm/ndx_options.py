"""qm.ndx_options — Nasdaq-100 index options (NDX, NDXP) from Databento OPRA: daily open interest and contract definitions,
and a daily gamma-exposure (GEX) profile.

    download(start, end)   → data-cache/databento/opra/NDX_{statistics,definition}_*.dbn.zst (costs Databento credit)
    gex(day)               → per-strike GEX and totals for one day

GEX convention (as SqueezeMetrics / SpotGamma): dealers are assumed long calls and short puts held by customers →
call gamma counts +, put gamma −.  GEX($ per 1% move) = Σ OI · Γ · 100 · S² · 0.01.
Gamma uses Black-Scholes with one volatility for every strike: VXN (Nasdaq-100 volatility index, FRED series VXNCLS).
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

CACHE = Path(__file__).resolve().parents[1] / "data-cache"
RAW = CACHE / "databento" / "opra"
PARENTS = ["NDX.OPT", "NDXP.OPT"]


def download(start="2026-01-01", end="2026-11-28"):
    import databento as db
    c = db.Historical(os.environ["DATABENTO_API_KEY"])
    RAW.mkdir(parents=True, exist_ok=True)
    import time
    edges = list(pd.date_range(start, end, freq="MS").strftime("%Y-%m-%d"))
    edges = sorted(set([start] + edges + [end]))
    for schema in ("definition", "statistics"):
        for a, b in zip(edges[:-1], edges[1:]):                      # monthly chunks: one-year requests time out (504)
            p = RAW / f"NDX_{schema}_{a}_{b}.dbn.zst"
            if p.exists() and p.stat().st_size > 0:
                continue
            kw = dict(dataset="OPRA.PILLAR", symbols=PARENTS, stype_in="parent", schema=schema, start=a, end=b)
            for attempt in range(4):
                try:
                    cost = c.metadata.get_cost(**kw)
                    c.timeseries.get_range(**kw, path=str(p))
                    print(f"  {schema} {a}..{b}: ${cost:.2f}", flush=True)
                    break
                except Exception as e:
                    p.unlink(missing_ok=True)
                    print(f"  {schema} {a}..{b}: retry {attempt + 1} ({str(e)[:60]})", flush=True)
                    time.sleep(20)


def _store(schema):
    import databento as db
    files = sorted(RAW.glob(f"NDX_{schema}_*.dbn.zst"))
    return pd.concat([db.DBNStore.from_file(f).to_df() for f in files])


def tables():
    """(definitions, open interest) as DataFrames, cached as data-cache/ndx_opt.pkl. Files are streamed in chunks."""
    p = CACHE / "ndx_opt.pkl"
    if p.exists():
        return pd.read_pickle(p)
    import databento as db
    defs = []
    for f in sorted(RAW.glob("NDX_definition_*.dbn.zst")):
        for d in db.DBNStore.from_file(f).to_df(count=500_000):
            d = d[d.instrument_class.astype(str).isin(["C", "P"])]
            defs.append(d.reset_index()[["instrument_id", "raw_symbol", "instrument_class", "strike_price", "expiration"]].drop_duplicates("instrument_id", keep="last"))
    defs = pd.concat(defs).drop_duplicates("instrument_id", keep="last").set_index("instrument_id")
    oi, q = [], []
    for f in sorted(RAW.glob("NDX_statistics_*.dbn.zst")):
        for s_ in db.DBNStore.from_file(f).to_df(count=2_000_000):
            day = s_.index.tz_convert("America/New_York").normalize().tz_localize(None)
            s_ = s_.assign(day=day)
            o = s_[s_.stat_type == 9]                                    # open interest (as of the previous close), morning
            if len(o): oi.append(o[["day", "instrument_id", "quantity"]].drop_duplicates(["day", "instrument_id"]))
            bq = s_[s_.stat_type.isin([7, 8])]                           # 7 lowest offer, 8 highest bid at the close
            if len(bq): q.append(bq[["day", "instrument_id", "stat_type", "price"]])
        print("  stats", f.name, flush=True)
    oi = pd.concat(oi).rename(columns={"quantity": "oi"}).drop_duplicates(["day", "instrument_id"], keep="last")
    q = pd.concat(q).drop_duplicates(["day", "instrument_id", "stat_type"], keep="last")
    q = q.pivot_table(index=["day", "instrument_id"], columns="stat_type", values="price").rename(columns={7: "ask", 8: "bid"}).reset_index()
    oi = (oi, q)
    pd.to_pickle((defs, oi), p)
    return defs, oi


R_RATE = 0.04


def _nd(x):
    return np.exp(-0.5 * x * x) / np.sqrt(2 * np.pi)


def _ncdf(x):
    from scipy.special import ndtr  # noqa: F401  (fast path if scipy exists)
    return ndtr(x)


def _cdf(x):
    try:
        return _ncdf(x)
    except Exception:
        import math
        return 0.5 * (1 + np.vectorize(math.erf)(x / np.sqrt(2)))


def _bs_price(S, K, T, sig, call):
    d1 = (np.log(S / K) + (R_RATE + 0.5 * sig ** 2) * T) / (sig * np.sqrt(T)); d2 = d1 - sig * np.sqrt(T)
    c = S * _cdf(d1) - K * np.exp(-R_RATE * T) * _cdf(d2)
    return np.where(call, c, c - S + K * np.exp(-R_RATE * T))


def _iv(S, K, T, price, call, fallback):
    """Vectorised bisection for implied volatility; fallback where the price is unusable."""
    lo, hi = np.full(len(K), 0.02), np.full(len(K), 3.0)
    ok = np.isfinite(price) & (price > 0)
    intrinsic = np.where(call, np.maximum(S - K * np.exp(-R_RATE * T), 0), np.maximum(K * np.exp(-R_RATE * T) - S, 0))
    ok &= price > intrinsic + 1e-6
    for _ in range(40):
        mid = (lo + hi) / 2
        pr = _bs_price(S, K, T, mid, call)
        up = pr > price
        hi = np.where(up, mid, hi); lo = np.where(up, lo, mid)
    iv = (lo + hi) / 2
    return np.where(ok & (iv > 0.03) & (iv < 2.9), iv, fallback)


def _gamma(S, K, T, sig):
    d1 = (np.log(S / K) + (R_RATE + 0.5 * sig ** 2) * T) / (sig * np.sqrt(T))
    return _nd(d1) / (S * sig * np.sqrt(T))


def daily(start="2026-01-01", save=True):
    """Daily NDX GEX known BEFORE the open of `day`: OI published that morning (positions as of the previous close),
    previous close of NDX and per-contract implied vol from the previous close's bid/ask mid (VXN as fallback).
    Columns: ndx, vxn, gex ($ per 1% move), gex_calls, gex_puts, flip (gamma-flip level), call_wall, put_wall, contracts, iv_share."""
    from .data import yahoo_daily
    defs, (oi, q) = tables()
    S = yahoo_daily("^NDX", adj=False)
    V = yahoo_daily("^VXN", adj=False) / 100
    qdays = np.array(sorted(q.day.unique()))
    rows = []
    for day, x in oi[oi.day >= start].groupby("day"):
        dk = str(day.date())
        prev = [d for d in S.index if d < dk]
        if not prev:
            continue
        s0, v0 = float(S[prev[-1]]), float(V[[d for d in V.index if d < dk][-1]])
        x = x[x.oi > 0].join(defs, on="instrument_id", how="inner")
        exp = pd.to_datetime(x.expiration, utc=True).dt.tz_localize(None)
        T = ((exp - day).dt.total_seconds() / (365 * 86400)).to_numpy()
        x, T = x[T > 0], T[T > 0]
        if x.empty:
            continue
        qd = qdays[qdays < day]
        px = np.full(len(x), np.nan)
        if len(qd):
            qq = q[q.day == qd[-1]].set_index("instrument_id")
            m = x.instrument_id.map(((qq.bid + qq.ask) / 2).where((qq.bid > 0) & (qq.ask > 0)))
            px = m.to_numpy(float)
        K = x.strike_price.to_numpy(float)
        call = x.instrument_class.astype(str).to_numpy() == "C"
        T = np.maximum(T, 1 / 365 / 6.5)
        iv = _iv(s0, K, T, px, call, v0)
        sign = np.where(call, 1.0, -1.0)
        w = x.oi.to_numpy(float) * 100 * 0.01
        g = lambda s: float((sign * w * _gamma(s, K, T, iv) * s * s).sum())
        grid = s0 * np.linspace(0.9, 1.1, 161)
        prof = np.array([g(v) for v in grid])
        flip = np.nan
        ch = np.flatnonzero(np.sign(prof[:-1]) != np.sign(prof[1:]))
        if len(ch):
            k = ch[np.argmin(np.abs(grid[ch] - s0))]
            flip = grid[k] - prof[k] * (grid[k + 1] - grid[k]) / (prof[k + 1] - prof[k])
        per = pd.Series(sign * w * _gamma(s0, K, T, iv) * s0 * s0, index=K).groupby(level=0).sum()
        rows.append(dict(day=day, ndx=s0, vxn=v0, gex=g(s0), gex_calls=per[per > 0].sum(), gex_puts=per[per < 0].sum(),
                         flip=flip, call_wall=per.idxmax(), put_wall=per.idxmin(), contracts=len(x), iv_share=float(np.mean(iv != v0))))
    out = pd.DataFrame(rows).set_index("day")
    if save:
        out.to_csv(CACHE / "ndx_gex_2026.csv")
    return out
