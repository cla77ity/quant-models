"""
34 · Crypto market making: does a limit order resting at the best quote make money?
Run:  python models/34-crypto-market-making/model.py

A market maker quotes a buy at the best bid and a sell at the best ask. Its income is half the spread (+ the exchange rebate),
its loss is adverse selection: orders get filled more often right before price moves against them.
Standard check — markout: every trade where a taker hit the best price is treated as a fill of our
limit at that price, and we look at the mid after 1 / 10 / 60 seconds. Maker P&L = side × (mid after Δ − our price).

Two queue assumptions:
    • optimistic — we are first in the queue: any trade at the best price fills us;
    • pessimistic — we are last: only a trade that consumed the whole level fills us
      (the best price moved after it) — exactly the trades that are most often informed.
Maker fees: Binance VIP 0 +1.8 bp, Hyperliquid base +1.5 bp, Hyperliquid top tiers rebate −0.2 bp.
Data: Binance USDⓈ-M bookTicker (every best-quote change) + aggTrades, 8 days from 06.2023 to 03.2024,
12:00–18:00 UTC window (London + New York). Coins: BTC, ETH, SOL, DOGE, ARB (most to least liquid).
"""
import io
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_universe as bu  # noqa: E402

SYMS = ("BTC", "ETH", "SOL", "DOGE", "ARB")
DAYS = ("2023-06-14", "2023-08-09", "2023-09-20", "2023-10-25", "2023-11-15", "2024-01-10", "2024-02-21", "2024-03-20")
W0, W1 = 12, 18
LAGS = (1_000, 10_000, 60_000)
FEES = {"Binance VIP0 +1.8": 1.8, "Hyperliquid base +1.5": 1.5, "Hyperliquid rebate −0.2": -0.2}
OUT = ROOT / "data-cache" / "mm34"


def _read(blob, cols):
    z = zipfile.ZipFile(io.BytesIO(blob))
    with z.open(z.namelist()[0]) as f:
        head = f.peek(64)[:64].decode(errors="ignore")
        has_h = not head[:1].isdigit()
        for ch in pd.read_csv(f, header=0 if has_h else None, usecols=cols, chunksize=3_000_000):
            yield ch


def one(sym, day):
    p = OUT / f"{sym}_{day}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    pair = f"{sym}USDT"
    t0 = pd.Timestamp(day + f" {W0:02d}:00", tz="UTC").value // 10**6
    t1 = pd.Timestamp(day + f" {W1:02d}:00", tz="UTC").value // 10**6
    bt = bu._get(f"{bu.DATA}data/futures/um/daily/bookTicker/{pair}/{pair}-bookTicker-{day}.zip")
    at = bu._get(f"{bu.DATA}data/futures/um/daily/aggTrades/{pair}/{pair}-aggTrades-{day}.zip")
    if not bt or not at:
        return None
    parts = []
    for ch in _read(bt, [1, 3, 5]):                  # bid, ask, transaction_time
        ch.columns = ["bid", "ask", "t"]
        ch = ch[(ch.t >= t0 - 60_000) & (ch.t <= t1 + 120_000)]
        if len(ch):
            parts.append(ch)
    book = pd.concat(parts).sort_values("t", kind="stable")
    book = book[book.ask > book.bid]
    tr = []
    for ch in _read(at, [1, 2, 5, 6]):
        ch.columns = ["p", "q", "t", "m"]
        ch = ch[(ch.t >= t0) & (ch.t < t1)]
        if len(ch):
            tr.append(ch)
    tr = pd.concat(tr).sort_values("t", kind="stable")
    tr["mk"] = np.where(tr.m.astype(str).str.lower().eq("true"), 1, -1)   # +1: the taker sold → the maker bought
    bt_t = book.t.to_numpy(); bid = book.bid.to_numpy(); ask = book.ask.to_numpy(); mid = (bid + ask) / 2
    tt = tr.t.to_numpy()
    k = np.searchsorted(bt_t, tt, side="right") - 1      # book before the trade
    ok = k >= 0
    tr, k, tt = tr[ok], k[ok], tt[ok]
    touch = np.where(tr.mk.to_numpy() > 0, bid[k], ask[k])
    sp = (ask[k] - bid[k]) / mid[k] * 1e4
    # did the trade consume the whole level: the best price on that side moved within 50 ms after the trade
    k2 = np.searchsorted(bt_t, tt + 50, side="right") - 1
    cleared = np.where(tr.mk.to_numpy() > 0, bid[k2] < touch, ask[k2] > touch)
    res = dict(sym=sym, day=day, spread=sp, cleared=cleared)
    for L in LAGS:
        kL = np.searchsorted(bt_t, tt + L, side="right") - 1
        res[f"m{L // 1000}"] = tr.mk.to_numpy() * (mid[kL] - touch) / touch * 1e4
    df = pd.DataFrame(res)
    df["usd"] = (tr.p * tr.q).to_numpy()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(p)
    return df


if __name__ == "__main__":
    jobs = [(s, d) for s in SYMS for d in DAYS]
    with ThreadPoolExecutor(3) as ex:
        dfs = [x for x in ex.map(lambda j: one(*j), jobs) if x is not None]
    D = pd.concat(dfs)
    print(f"trades in the sample: {len(D):,} · days: {D.day.nunique()}")
    print("\n== Spread and P&L of a limit at the best price, bp per fill (before fees)")
    print(f"  {'coin':<6}{'median spread':>14}{'half-spread':>11} | {'optimist 1s / 10s / 60s':>28} | {'pessimist 1s / 10s / 60s':>28} | share consuming the level")
    for s in SYMS:
        q = D[D.sym == s]
        if not len(q):
            continue
        o = [q[f"m{L // 1000}"].mean() for L in LAGS]
        c = q[q.cleared]
        pz = [c[f"m{L // 1000}"].mean() for L in LAGS]
        print(f"  {s:<6}{q.spread.median():>14.2f}{q.spread.median() / 2:>11.2f} | {o[0]:+8.2f} {o[1]:+8.2f} {o[2]:+8.2f}   | {pz[0]:+8.2f} {pz[1]:+8.2f} {pz[2]:+8.2f}   | {q.cleared.mean():.0%}")
    print("\n== After maker fees, 10-second horizon (bp per fill)")
    for s in SYMS:
        q = D[D.sym == s]
        o, pz = q.m10.mean(), q[q.cleared].m10.mean()
        print(f"  {s:<6}" + "  ".join(f"{n}: opt {o - f:+.2f} / pess {pz - f:+.2f}" for n, f in FEES.items()))
    print("\n== By day (optimist, 10 s, before fees) — stability")
    print(D.groupby(["sym", "day"]).m10.mean().unstack().round(2).to_string())
