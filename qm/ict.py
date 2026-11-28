"""
qm.ict — ICT engine.

What it does on every 5-minute candle (New York time):
    1. When a 15-minute candle closes — looks for new zones:
         RB  (rejection block) — an extreme candle with a long wick and above-average volume;
         OB  (order block)     — the last opposite candle before an impulse that closed beyond it;
         FVG (fair value gap)  — a gap between candles 1 and 3 around an impulsive middle candle;
       and 5/5 swing pivots → liquidity pools (SH / SL, equal highs/lows EQH / EQL).
    2. Day / week / session liquidity pools: PDH/PDL, PWH/PWL, Asia, London and NY AM high-low.
    3. Pool sweeps: price trades through a level — the pool is removed and added to `swept` (swept on this candle).
    4. Zones: touch of the edge → (for trace) a trade record; a zone is removed on a close-through break, a failure (touch without
       a 1.5×ATR reaction within 60 min) or expiry.
    5. Key opens 00:00 / 09:30 / 10:00: "sweep + reclaim" — price is pushed through the level and comes back.
    6. hook(state) — strategies (qm.setups) read zones / pools / opens after every candle.

proxy=True — QQQ/SPY perp data as an NQ/ES proxy: candles outside CME hours (weekends, the 17:00–18:00 break) are skipped.
Probability statistics and the daily plan of the original indicator do not affect trades and are not ported.
"""
from datetime import date as _date, timedelta

import numpy as np

from .intraday import ny

MIN, HR, DAY = 60_000, 3_600_000, 86_400_000
P = dict(rbL=3, wickATR=0.5, wickPct=35, volZ=0.5, volBase=20, rbMaxH=24, obDispATR=1.0, obVolZ=0.5, obMaxH=48,
         fvgMinATR=0.3, fvgMaxH=24, piv=5, poolMaxH=72, maxPools=60, reactATR=1.5, reactMin=60, koMinExcATR=0.15, koVolZ=0.3)
KO_T = {"00:00": "KO00", "09:30": "KO0930", "10:00": "KO1000"}


def sess_of(m):
    """Session by minute of day (NY): AM 09:30–12:00, PM 13:00–16:00, otherwise OTHER."""
    return "AM" if 570 <= m < 720 else "PM" if 780 <= m < 960 else "OTHER"


def atr14(h, l, c):
    """Wilder ATR over 14 candles (the first 14 are a simple mean). None until 14 candles are available."""
    n, out, a = len(h), [None] * len(h), 0.0
    for i in range(1, n):
        tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        a = a + tr / 14 if i <= 14 else a + (tr - a) / 14
        if i >= 14:
            out[i] = a
    return out


def mean_sd(arr, i, length):
    """Mean and standard deviation of the `length` values BEFORE index i (i excluded). None if there are not enough."""
    if i < length:
        return None
    s = s2 = 0.0
    for k in range(i - 1, i - length - 1, -1):       # fixed summation order for reproducible floats
        x = float(arr[k])
        s += x
        s2 += x * x
    m = s / length
    return m, np.sqrt(max(0.0, s2 / length - m * m))


def vol_z(v, length=20):
    """Volume z-score: how far the candle's volume is above the mean of the previous `length` candles (in sigmas)."""
    # Sums are taken directly over the window, from candle i-1 backwards. A cumulative sum of squared volumes over the whole history
    # would reach 1e15 and lose precision — and z is compared with a threshold, so the error could flip a signal.
    vl = v.tolist()
    z = np.zeros(len(vl))
    for i in range(length, len(vl)):
        s = s2 = 0.0
        for k in range(i - 1, i - length - 1, -1):
            x = vl[k]
            s += x
            s2 += x * x
        m = s / length
        sd = np.sqrt(max(0.0, s2 / length - m * m))
        z[i] = (vl[i] - m) / sd if sd > 0 else 0.0
    return z


def run(k15, k5, proxy=True, trace=None, hook=None):
    """Run the engine. k15 / k5 — dicts of arrays t, o, h, l, c, v (qm.intraday.klines).
    trace — list that receives first zone touches and open reclaims (for model 02 backtests).
    hook(state) — called after every 5m candle: state = dict(j, t, min, A, zones, pools, opens, swept)."""
    t15, o, h, l, c, v = k15["t"], k15["o"], k15["h"], k15["l"], k15["c"], k15["v"]
    n15 = len(t15)
    atr = atr14(h, l, c)
    z15 = vol_z(v, P["volBase"])
    min15 = ny(t15)[1]

    t5, o5, h5, l5, c5, v5 = k5["t"], k5["o"], k5["h"], k5["l"], k5["c"], k5["v"]
    z5 = vol_z(v5, 20)
    d5, m5, w5 = ny(t5)

    def closed(j):
        """Hours when CME futures do not trade (the perp still prints candles — they are skipped)."""
        if not proxy:
            return False
        dw, mn = w5[j], m5[j]
        return dw == 5 or (dw == 6 and mn < 1080) or (dw == 4 and mn >= 1020) or (1020 <= mn < 1080)

    st = dict(atr=None, lastPh=None, lastPl=None, lastBslT=None, lastSslT=None)
    zones, pools = [], []
    tol = lambda: 0.03 * (st["atr"] or 1)

    def add_pool(price, kind, tag, start, now):
        """New liquidity pool. If a matching one exists within 0.03 ATR — strengthen it (equal highs/lows)."""
        if price is None or not np.isfinite(price):
            return
        for p in pools:
            if p["kind"] == kind and abs(p["price"] - price) <= tol():
                p["touches"] += 1
                p["price"] = (p["price"] * (p["touches"] - 1) + price) / p["touches"]
                if tag in ("SH", "SL"):
                    if p["tag"] in ("SH", "SL", "EQH", "EQL"):
                        p["tag"] = "EQH" if kind == "BSL" else "EQL"
                else:
                    p["tag"] = tag
                return
        pools.append(dict(kind=kind, tag=tag, price=price, touches=1, start=start, created=now))
        if len(pools) > P["maxPools"]:                    # too many pools — drop the weakest
            score = lambda p: p["touches"] * 10 + (now - p["created"]) / HR * 0.5
            wi = 0
            for i, p in enumerate(pools):
                if score(p) < score(pools[wi]):
                    wi = i
            pools.pop(wi)

    def dup_zone(kind, bull, ce):
        return any(z["kind"] == kind and z["bull"] == bull and abs(z["ce"] - ce) <= tol() * 5 for z in zones)

    def detect15(i, now):
        """Zone search at the close of 15m candle i."""
        A = atr[i - 1]
        if A is None or i < 22:
            return
        st["atr"] = A
        hi_all, lo_all = h[i - P["rbL"]:i + 1].max(), l[i - P["rbL"]:i + 1].min()
        body_top, body_bot, rng = max(o[i], c[i]), min(o[i], c[i]), h[i] - l[i]
        wick_ok = lambda w: w >= P["wickATR"] * A and rng > 0 and w / rng * 100 >= P["wickPct"]
        m0, span = min15[i], 15 * MIN
        in_macro = m0 + 15 > 590 and m0 < 610
        swept_near = lambda s: s is not None and t15[i] - span <= s < t15[i] + 2 * span
        # RB: extreme of the last rbL candles + long wick + above-average volume
        if h[i] >= hi_all and wick_ok(h[i] - body_top) and z15[i] >= P["volZ"] and not dup_zone("RB", False, (h[i] + body_top) / 2):
            zones.append(dict(kind="RB", bull=False, wickExt=h[i], bodyExt=body_top, ce=(h[i] + body_top) / 2, start=t15[i], created=now,
                              maxH=P["rbMaxH"], inMacro=in_macro, swept=swept_near(st["lastBslT"]), vz=z15[i]))
        if l[i] <= lo_all and wick_ok(body_bot - l[i]) and z15[i] >= P["volZ"] and not dup_zone("RB", True, (l[i] + body_bot) / 2):
            zones.append(dict(kind="RB", bull=True, wickExt=l[i], bodyExt=body_bot, ce=(l[i] + body_bot) / 2, start=t15[i], created=now,
                              maxH=P["rbMaxH"], inMacro=in_macro, swept=swept_near(st["lastSslT"]), vz=z15[i]))
        # OB: opposite candle followed by an impulse that closed beyond its extreme
        if c[i - 1] < o[i - 1] and c[i] > h[i - 1] and c[i] - l[i - 1] >= P["obDispATR"] * A and z15[i] >= P["obVolZ"] and not dup_zone("OB", True, (h[i - 1] + l[i - 1]) / 2):
            zones.append(dict(kind="OB", bull=True, wickExt=l[i - 1], bodyExt=h[i - 1], ce=(h[i - 1] + l[i - 1]) / 2, start=t15[i - 1], created=now, maxH=P["obMaxH"]))
        if c[i - 1] > o[i - 1] and c[i] < l[i - 1] and h[i - 1] - c[i] >= P["obDispATR"] * A and z15[i] >= P["obVolZ"] and not dup_zone("OB", False, (h[i - 1] + l[i - 1]) / 2):
            zones.append(dict(kind="OB", bull=False, wickExt=h[i - 1], bodyExt=l[i - 1], ce=(h[i - 1] + l[i - 1]) / 2, start=t15[i - 1], created=now, maxH=P["obMaxH"]))
        # FVG: gap between candles i-2 and i, middle candle with above-average volume
        vb = mean_sd(v, i - 1, P["volBase"])
        vol_ok = vb is not None and v[i - 1] > vb[0]
        if vol_ok and h[i - 2] < l[i] and l[i] - h[i - 2] >= P["fvgMinATR"] * A:
            zones.append(dict(kind="FVG", bull=True, top=l[i], bottom=h[i - 2], ce=(l[i] + h[i - 2]) / 2, start=t15[i - 2], created=now, maxH=P["fvgMaxH"]))
        if vol_ok and l[i - 2] > h[i] and l[i - 2] - h[i] >= P["fvgMinATR"] * A:
            zones.append(dict(kind="FVG", bull=False, top=l[i - 2], bottom=h[i], ce=(l[i - 2] + h[i]) / 2, start=t15[i - 2], created=now, maxH=P["fvgMaxH"]))
        # 5/5 swing pivot (confirmed 5 candles later) → liquidity pool
        p = i - P["piv"]
        if p >= P["piv"]:
            win_h, win_l = np.delete(h[p - P["piv"]:p + P["piv"] + 1], P["piv"]), np.delete(l[p - P["piv"]:p + P["piv"] + 1], P["piv"])
            if (win_h < h[p]).all() and st["lastPh"] != t15[p]:
                st["lastPh"] = t15[p]; add_pool(h[p], "BSL", "SH", t15[p], now)
            if (win_l > l[p]).all() and st["lastPl"] != t15[p]:
                st["lastPl"] = t15[p]; add_pool(l[p], "SSL", "SL", t15[p], now)

    def day_key(j):
        """The CME trading day starts at 18:00 NY: evening candles belong to the next date."""
        if proxy and m5[j] >= 1080:
            return (_date.fromisoformat(d5[j]) + timedelta(days=1)).isoformat()
        return d5[j]

    def week_key(dk):
        d = _date.fromisoformat(dk)
        return (d - timedelta(days=d.weekday())).isoformat()

    cur_day = dH = dL = cur_week = wH = wL = None
    sess = {"ASIA": dict(a=1200, b=1440, inside=False), "LDN": dict(a=120, b=300, inside=False), "AM": dict(a=570, b=720, inside=False)}
    opens = {"00:00": None, "09:30": None, "10:00": None}
    ko, mid_date, p15 = {}, None, 0

    for j in range(len(t5)):
        t = int(t5[j])
        while p15 < n15 and t15[p15] + 15 * MIN <= t:          # every 15m candle closed by now
            detect15(p15, int(t15[p15]) + 15 * MIN)
            p15 += 1
        if st["atr"] is None or closed(j):
            continue
        A, H5, L5, C5, mn = st["atr"], h5[j], l5[j], c5[j], int(m5[j])
        S, swept_now = sess_of(mn), []

        # key opens: reset on a new New York day
        if d5[j] != mid_date:
            mid_date = d5[j]
            opens = dict.fromkeys(opens)
            ko = {}
        if mn == 0: opens["00:00"] = o5[j]
        if mn == 570: opens["09:30"] = o5[j]
        if mn == 600: opens["10:00"] = o5[j]

        # day and week pools
        dk = day_key(j)
        if dk != cur_day:
            if cur_day is not None and dH is not None:
                add_pool(dH, "BSL", "PDH", t, t); add_pool(dL, "SSL", "PDL", t, t)
            cur_day, dH, dL = dk, H5, L5
            wk = week_key(dk)
            if wk != cur_week:
                if cur_week is not None and wH is not None:
                    add_pool(wH, "BSL", "PWH", t, t); add_pool(wL, "SSL", "PWL", t, t)
                cur_week, wH, wL = wk, H5, L5
        dH, dL, wH, wL = max(dH, H5), min(dL, L5), max(wH, H5), min(wL, L5)
        # session pools: when a session ends its high and low become liquidity levels
        for name, s in sess.items():
            ins = s["a"] <= mn < s["b"]
            if ins and not s["inside"]:
                s["hi"], s["lo"] = H5, L5
            elif ins:
                s["hi"], s["lo"] = max(s["hi"], H5), min(s["lo"], L5)
            if not ins and s["inside"]:
                add_pool(s["hi"], "BSL", "LDN H" if name == "LDN" else name + " H", t, t)
                add_pool(s["lo"], "SSL", "LDN L" if name == "LDN" else name + " L", t, t)
            s["inside"] = ins

        # pool sweeps: price trades through the level (or the pool expires after 72 hours)
        for i in range(len(pools) - 1, -1, -1):
            p = pools[i]
            swept = H5 > p["price"] if p["kind"] == "BSL" else L5 < p["price"]
            if swept:
                st["lastBslT" if p["kind"] == "BSL" else "lastSslT"] = t
                swept_now.append(dict(kind=p["kind"], tag=p["tag"], price=p["price"]))
            if swept or t - p["created"] > P["poolMaxH"] * HR:
                pools.pop(i)

        # zones: touch, reaction, break / failure / expiry
        for i in range(len(zones) - 1, -1, -1):
            z = zones[i]
            if t < z["created"]:
                continue
            fvg = z["kind"] == "FVG"
            edge = (z["top"] if z["bull"] else z["bottom"]) if fvg else z["bodyExt"]
            if not z.get("touched") and (L5 <= edge if z["bull"] else H5 >= edge):
                z["touched"], z["touchT"] = True, t
                if trace is not None:
                    trace.append(dict(kind=z["kind"], bull=z["bull"], t=t, j=j, entry=edge, stop=((z["bottom"] if z["bull"] else z["top"]) if fvg else z["wickExt"]),
                                      ce=z["ce"], atr=A, sess=S, min=mn, inMacro=bool(z.get("inMacro")), swept=bool(z.get("swept")), vz=z.get("vz"), created=z["created"]))
            if z.get("touched"):
                z["mfe"] = max(z.get("mfe", 0.0), H5 - edge if z["bull"] else edge - L5)
                if not z.get("reacted") and z["mfe"] >= P["reactATR"] * A:
                    z["reacted"] = True
            invalid = ((C5 < z["bottom"]) if z["bull"] else (C5 > z["top"])) if fvg else ((C5 < z["wickExt"]) if z["bull"] else (C5 > z["wickExt"]))
            failed = z.get("touched") and not z.get("reacted") and t - z["touchT"] > P["reactMin"] * MIN
            expired = (not z.get("touched") and t - z["created"] > z["maxH"] * HR) or t - z["created"] > 3 * z["maxH"] * HR
            if invalid or failed or expired:
                zones.pop(i)

        # key opens: sweep through the level one way, then reclaim
        for name, px in opens.items():
            if px is None:
                continue
            s = ko.setdefault(name, dict(side=None, armed=False, dir=None, ext=None))
            cur = "above" if C5 > px else "below"
            if s["side"] is None:
                s["side"] = cur
            elif cur != s["side"]:
                depth = 0.0 if s["ext"] is None else abs(s["ext"] - px)
                z_ok, fire = z5[j] >= P["koVolZ"], None
                if cur == "above":
                    if s["armed"] and s["dir"] == "down" and depth >= P["koMinExcATR"] * A and z_ok:
                        fire, s["armed"] = "LONG", False
                    else:
                        s["armed"], s["dir"], s["ext"] = True, "up", H5
                else:
                    if s["armed"] and s["dir"] == "up" and depth >= P["koMinExcATR"] * A and z_ok:
                        fire, s["armed"] = "SHORT", False
                    else:
                        s["armed"], s["dir"], s["ext"] = True, "down", L5
                s["side"] = cur
                if fire and trace is not None:      # entry at the reclaim candle close, stop 0.5 ATR beyond the level
                    trace.append(dict(kind=KO_T[name], bull=fire == "LONG", t=t, j=j, entry=C5, stop=px - 0.5 * A if fire == "LONG" else px + 0.5 * A,
                                      level=px, ext=s["ext"], atr=A, sess=S, min=mn, atClose=True))
            elif s["armed"]:
                s["ext"] = min(s["ext"], L5) if s["dir"] == "down" else max(s["ext"], H5)

        if hook:
            hook(dict(j=j, t=t, min=mn, A=A, zones=zones, pools=pools, opens=opens, swept=swept_now))
