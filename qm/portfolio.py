"""
qm.portfolio — daily portfolio engine.

Backtest steps (function backtest):
    1. Each day: P&L of yesterday's positions = Σ weight × (asset return + carry) − broker holding fee.
    2. On a rebalance day: a signal per market (trend / carry / risk parity / SMA filter ...).
    3. Raw weight = signal / market volatility, so each market contributes roughly equal risk (risk parity).
    4. Scale the whole portfolio so that its expected volatility equals the target (e.g. 10% a year).
       Expected portfolio volatility = √(wᵀ Σ w), Σ — covariance matrix of returns over the last L days.
    5. Cap gross leverage, skip small changes (no-trade band), pay the spread on position changes.

Notation: T — number of days, N — number of markets, R[i, t] — return of market i on day t, w — weights (fraction of capital;
0.15 = a position worth 15% of capital, negative = short).
"""
from dataclasses import dataclass
from datetime import date as _date

import numpy as np

from . import data
from . import risk

USD_RATE = "IR3TIB01USM156N"


@dataclass
class Asset:
    key: str                 # market name: "US500"
    sym: str                 # Yahoo ticker: "SPY"
    cost: float = 1.0        # spread + commission in basis points per unit of weight change
    fund: bool = False       # True: total-return ETF used as a CFD — longs pay the USD rate
    inv: bool = False        # True: USD/XXX quote (JPY=X) — sign flipped to get XXX vs USD
    rate: str = None         # FRED series with the currency's rate (for carry)
    markup: float = None     # broker holding markup per year (None — use the global parameter)
    cls: str = ""            # asset class: "eq" (equities), "metal" ...
    rp: bool = False         # included in risk parity
    max_move: float = 0.15   # a daily move larger than this is treated as a bad tick (zeroed)


# ------------------------------------------------------------------ data

def build_data(assets, start="2003-01-01"):
    """Prepares everything for a backtest on one calendar:
    R  — simple daily returns (for P&L), RL — log returns (for signals),
    carry — daily carry (rate differential / funding cost), active — market has traded > 260 days,
    vol — 60-day annualised volatility."""
    prices = {a.key: data.yahoo_daily(a.sym, adj=a.fund) for a in assets}
    rates = {a.key: data.fred(a.rate) for a in assets if a.rate}
    usd = data.fred(USD_RATE)

    # common calendar: every weekday on which at least one market traded
    days = set()
    for s in prices.values():
        for d in s.index:
            if d >= start and _date.fromisoformat(d).weekday() < 5:
                days.add(d)
    dates = sorted(days)
    T, N = len(dates), len(assets)

    RL = np.zeros((N, T)); carry = np.zeros((N, T)); active = np.zeros((N, T), bool); diff = np.full((N, T), np.nan)
    bad = {}
    for i, a in enumerate(assets):
        p = prices[a.key].to_dict()
        last, first, bad[a.key] = None, None, 0
        for t, d in enumerate(dates):
            px = p.get(d)
            if px is not None:
                if last is not None:
                    x = np.log(px / last) * (-1 if a.inv else 1)
                    if abs(x) > a.max_move:      # bad tick in the data: zero it
                        x, bad[a.key] = 0.0, bad[a.key] + 1
                    RL[i, t] = x
                first = t if first is None else first
                last = px
            active[i, t] = first is not None and t - first > 260
            ru = data.rate_on(usd, d)
            if a.rate:
                rf = data.rate_on(rates[a.key], d)
                if rf is not None and ru is not None:
                    diff[i, t] = rf - ru
                    carry[i, t] = (rf - ru) / 100 / 252      # holding the higher-yielding currency earns the differential
            if a.fund and ru is not None:
                carry[i, t] = -ru / 100 / 252                # index CFD: longs pay the USD rate
    # 60-day volatility (root of the mean squared log return × 252)
    # sum of squares over [t-59, t] = cumulative sum at t minus cumulative sum at t-60
    sq = np.cumsum(RL ** 2, axis=1)
    vol = np.zeros((N, T))
    vol[:, 60:] = np.sqrt(np.clip(sq[:, 60:] - sq[:, :T - 60], 0, None) / 60 * 252)
    return dict(dates=dates, R=np.expm1(RL), RL=RL, carry=carry, active=active, vol=vol, diff=diff, assets=assets, bad=bad)


def mask(D, keep):
    """Copy of the data where only markets in `keep` trade (the rest are switched off)."""
    act = D["active"].copy()
    for i, a in enumerate(D["assets"]):
        if a.key not in keep:
            act[i] = False
    return {**D, "active": act}


# ------------------------------------------------------------------ backtest

def backtest(D, strategy="combo", target=0.10, rebal=5, markup=0.01, markup_mult=1.0, cost_mult=1.0, gross=6.0,
             horizons=(21, 63, 252), n_carry=3, cov_len=120, band=None, wts=None, weights=None, fixed=False, only=None, sma_n=200):
    """Returns a dict: ret — daily strategy returns, lev — daily leverage, w_hist — weights at each rebalance.

    strategy: trend | carry | combo | long | sma | trendLO | rp | rpsma | rptrend | weights
    target  — annual portfolio volatility target; rebal — rebalance every N days; cov_len — covariance window;
    band    — keep the weight if the change is smaller than this fraction (0.25 = 25%); wts — per-market weight multipliers."""
    dates, R, RL, carry, active, vol, assets = D["dates"], D["R"], D["RL"], D["carry"], D["active"], D["vol"], D["assets"]
    N, T = R.shape
    cum = np.cumsum(RL, axis=1)                     # cumulative log return = log(price / first price)
    mk = np.array([0.0 if markup == 0 else (a.markup if a.markup is not None else markup) * markup_mult for a in assets])
    cost = np.array([a.cost for a in assets]) * 1e-4 * cost_mult
    w = np.zeros(N)
    ret, lev, w_hist = np.zeros(T), np.zeros(T), []

    for t in range(260, T):
        # 1. today's P&L of yesterday's positions minus the holding fee (daily = annual / 252)
        r = np.sum(w * (R[:, t] + carry[:, t])) - np.sum(np.abs(w) * mk) / 252

        # 2–5. rebalance at the close
        if (t - 260) % rebal == 0:
            act = [i for i in range(N) if active[i, t] and vol[i, t] > 0]
            raw = np.zeros(N)
            # trend: mean sign of 1, 3 and 12-month returns (−1 … +1)
            s_trend = np.zeros(N)
            for i in act:
                s_trend[i] = np.mean([np.sign(cum[i, t] - cum[i, t - h]) for h in horizons])
            # carry: long the n_carry highest-yielding currencies, short the n_carry lowest
            s_carry = np.zeros(N)
            cur = sorted([i for i in act if assets[i].rate and not np.isnan(D["diff"][i, t])], key=lambda i: -D["diff"][i, t])
            if len(cur) >= 2 * n_carry:
                for i in cur[:n_carry]: s_carry[i] = 1
                for i in cur[-n_carry:]: s_carry[i] = -1

            def above_sma(i, n):   # 1 if price is above its n-day average
                return 1.0 if np.exp(cum[i, t]) > np.mean(np.exp(cum[i, t - n + 1:t + 1])) else 0.0

            for i in act:
                a = assets[i]
                if only and a.key != only:
                    continue
                s = {"trend": lambda: s_trend[i], "carry": lambda: s_carry[i], "long": lambda: 1.0, "sma": lambda: above_sma(i, sma_n),
                     "trendLO": lambda: max(0.0, s_trend[i]), "rp": lambda: 1.0 if a.rp else 0.0,
                     "rpsma": lambda: above_sma(i, 200) if a.rp else 0.0,
                     "rptrend": lambda: 0.5 * (1.0 if a.rp else 0.0) + 0.5 * s_trend[i],
                     "weights": lambda: (weights or {}).get(a.key, 0.0)}.get(strategy, lambda: 0.5 * s_trend[i] + 0.5 * s_carry[i])()
                raw[i] = (s if fixed else s / vol[i, t]) * ((wts or {}).get(a.key, 1.0) if wts else 1.0)

            # 4. scale to the volatility target: portfolio σ = √(rawᵀ Σ raw) over the last cov_len days
            if fixed:
                k = 1.0
            else:
                X = R[act, t - cov_len + 1:t + 1]                 # returns of active markets over the window
                port = raw[act] @ X                                # daily returns of the raw portfolio over the window
                pv = np.sqrt(max(0.0, np.mean(port ** 2) - np.mean(port) ** 2) * 252)
                k = target / pv if pv > 0 else 0.0
            nw = raw * k
            g = np.abs(nw).sum()
            if g > gross:
                nw *= gross / g                                    # 5. leverage cap
            if band:
                small = (nw != 0) & (w != 0) & (np.abs(nw - w) < band * np.abs(w))
                nw[small] = w[small]                               # skip small changes to save the spread
            r -= np.sum(np.abs(nw - w) * cost)                     # spread on position changes
            w = nw
            w_hist.append((dates[t], w.copy()))
        ret[t], lev[t] = r, np.abs(w).sum()
    return dict(ret=ret, lev=lev, w_hist=w_hist)


def metrics(D, ret, start, end="2100"):
    """Risk metrics over the date range [start, end)."""
    idx = [t for t, d in enumerate(D["dates"]) if start <= d < end]
    return risk.summary(ret[idx])


def first_trading_day(D):
    """First date on which ALL markets trade (each has a year of history)."""
    return D["dates"][max(int(np.argmax(a)) for a in D["active"])]
