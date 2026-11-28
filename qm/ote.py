"""Building blocks for the OTE impulse model: higher-timeframe bars, fractal pivots, PD arrays (FVG / OB / RB)
with their consequent encroachment (CE), and the 4H structural trend.

All functions work in a "long world": for short setups prices are mirrored (high <-> -low) by `world()`,
so every rule is written once, for longs.
"""
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as _sw

from .ict import atr14

INF = 1 << 60
TF = {"5m": (5, 2 * 1440), "15m": (15, 5 * 1440), "1h": (60, 10 * 1440), "4h": (240, 30 * 1440)}  # bar minutes, zone life (min)
KINDS = ("FVG", "OB", "RB")


def world(D, side):
    """Mirror prices for shorts so that the code only handles longs."""
    W = {k: v for k, v in D.items() if not k.startswith("_")}
    if side < 0:
        W.update(o=-D["o"], h=-D["l"], l=-D["h"], c=-D["c"])
    W["side"] = side
    return W


def bars(D, minutes):
    """Higher-timeframe bars from 1m data (NY clock). `closed[i]` = last fully closed HTF bar at minute i."""
    loc = pd.to_datetime(pd.Series(D["t"]), unit="ms", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    key = ((loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(minutes=minutes)).to_numpy()
    g = pd.DataFrame(dict(k=key, o=D["o"], h=D["h"], l=D["l"], c=D["c"], i=np.arange(len(key)))).groupby("k", sort=True)
    B = dict(o=g.o.first().to_numpy(), h=g.h.max().to_numpy(), l=g.l.min().to_numpy(), c=g.c.last().to_numpy(),
             last=g.i.last().to_numpy())
    B["closed"] = np.searchsorted(g.k.first().index.to_numpy(), key) - 1
    return B


def pivots(h, l, n=2):
    """Fractal swing highs / lows with n bars on each side."""
    N = len(h)
    ph, pl = np.zeros(N, bool), np.zeros(N, bool)
    if N >= 2 * n + 1:
        Wh, Wl = _sw(h, 2 * n + 1), _sw(l, 2 * n + 1)
        ph[n:N - n] = (Wh[:, n] > Wh[:, :n].max(1)) & (Wh[:, n] >= Wh[:, n + 1:].max(1))
        pl[n:N - n] = (Wl[:, n] < Wl[:, :n].min(1)) & (Wl[:, n] <= Wl[:, n + 1:].min(1))
    return ph, pl


def structure_trend(W, minutes):
    """+1 after a close above the last confirmed swing high, −1 after a close below the last swing low."""
    B = bars(W, minutes)
    h, l, c = B["h"], B["l"], B["c"]
    hp, lp = pivots(h, l)
    tr = np.zeros(len(c))
    sh = sl = None
    t = 0
    for k in range(len(c)):
        if k >= 2 and hp[k - 2]:
            sh = h[k - 2]
        if k >= 2 and lp[k - 2]:
            sl = l[k - 2]
        if sh is not None and c[k] > sh:
            t = 1
        if sl is not None and c[k] < sl:
            t = -1
        tr[k] = t
    return dict(B=B, trend=tr)


def trend_up(T, minute):
    k = T["B"]["closed"][minute]
    return T["trend"][k] > 0 if k >= 3 else False


def pd_arrays(W):
    """Bullish PD arrays per timeframe: creation minute, CE price, first minute the CE is touched, expiry (ms), kind."""
    l1 = W["l"]
    Z = {}
    for name, (n_, life) in TF.items():
        B = bars(W, n_)
        o, h, l, c, last = B["o"], B["h"], B["l"], B["c"], B["last"]
        maxb = life // n_
        z = [(k, (h[k - 2] + l[k]) / 2, 0) for k in np.flatnonzero(l[2:] > h[:-2]) + 2]                          # FVG
        z += [(k + 1, (h[k] + l[k]) / 2, 1) for k in np.flatnonzero((c[:-1] < o[:-1]) & (c[1:] > h[:-1]))]     # OB
        bl, rg = np.minimum(o, c), h - l
        z += [(k, (l[k] + bl[k]) / 2, 2) for k in np.flatnonzero((rg > 0) & (bl - l >= 0.5 * rg))]             # RB
        z.sort()
        cr, ce, mm, ex, kd = [], [], [], [], []
        for k, x, kind in z:
            hit = np.flatnonzero(l[k + 1:k + 1 + maxb] <= x)
            if len(hit):
                kb = k + 1 + hit[0]
                a = last[kb - 1] + 1
                first = a + int(np.argmax(l1[a:last[kb] + 1] <= x))
            else:
                first = INF
            cr.append(last[k]); ce.append(x); mm.append(first); ex.append(W["t"][last[k]] + life * 60_000); kd.append(kind)
        Z[name] = dict(cr=np.array(cr), ce=np.array(ce), mm=np.array(mm), ex=np.array(ex), kd=np.array(kd))
    return Z


def active(Z, now, t_now, lo, hi):
    """CE of every live (untouched, unexpired) PD array inside [lo, hi] at minute `now`: [(price, tf, kind)]."""
    out = []
    for name, (n_, life) in TF.items():
        z = Z[name]
        a, b = np.searchsorted(z["cr"], [now - 2 * life, now + 1])
        if a >= b:
            continue
        ce, mm, ex = z["ce"][a:b], z["mm"][a:b], z["ex"][a:b]
        sel = np.flatnonzero((ce >= lo) & (ce <= hi) & (mm > now) & (ex > t_now))
        out += [(ce[k], name, KINDS[z["kd"][a + k]]) for k in sel]
    return out


def prepare(W):
    """Everything computed once per instrument and side."""
    B5 = bars(W, 5)
    atr5 = np.array([np.nan if x is None else x for x in atr14(B5["h"], B5["l"], B5["c"])])
    loc = pd.to_datetime(pd.Series(W["t"]), unit="ms", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    dk = ((loc + pd.Timedelta(hours=6)) - pd.Timestamp("1970-01-01")).dt.days.to_numpy()   # CME trading day 18:00→17:00
    return dict(B5=B5, atr5=atr5, Z=pd_arrays(W), dk=dk, T4h=structure_trend(W, 240))
