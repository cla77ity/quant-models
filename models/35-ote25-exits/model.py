"""
35 · Model 25 with different exits: break-even, trailing stop and partial targets. $25,000 account, NQ + ES, 2023–2026.
Run:  python models/35-ote25-exits/model.py

Entries — exactly model 25 (5m impulse, limit at 0.618, ≥ 1 CE confluence, 4H trend, stop under 0.79). Only exits change.

Risk per trade:
    • by confluences: 1 TF — 0.25%, 2 TF — 0.5%, 3+ TF — 0.75%;
    • fixed 0.25% / 0.5% / 0.75% — for comparison.
Goal "a trade makes at least 1.5% of the account": target = 1.5% ÷ risk, within 3–10R (0.25% → 6R, 0.5% → 3R, 0.75% → 3R).

TEST 1 · single target + break-even + trailing:
    B0 no trailing (stop and target only);
    T1 break-even at +1R, then the stop trails the last confirmed 5m swing low (−0.1 ATR);
    T2 break-even at +1.5R, then stop = high since entry − 2 ATR(5m);
    T3 steps: at +2R the stop moves to +1R, at +3R to +2R, etc.
    Each variant with a "1.5% ÷ risk" target and with a 10R target (let the trade run).
TEST 2 · partial targets (after the first target the stop goes to break-even; shares: 2 targets — 50/50, 3 targets — 50/25/25):
    fixed R: 2R/5R, 2R/4R/8R, 3R/6R/10R;
    liquidity: up to the first 3 liquidity levels above the entry no closer than 1R (impulse high, PDH, Asia and London highs,
    untaken 15m and 1H swings), the last ≤ 10R; no levels — a single 3R target.
Fills on 1m: stop and target in the same minute = stop; break-even and trailing switch on from the next minute;
exit 15:55. Costs 0.25 bp (CME futures) of trade notional.
Baseline — model 25 as is (2R target).
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_s = importlib.util.spec_from_file_location("m25_for_35", ROOT / "models/25-ote-impulse-conf/model.py")
m25 = importlib.util.module_from_spec(_s); _s.loader.exec_module(m25)
m22, m21, m19 = m25.m22, m25.m21, m25.m19
ACC = 25_000
BP = 0.25


def trades():
    """Model 25 trades (4H trend, stop 0.79) + their path in the long world + liquidity targets (cached)."""
    p = ROOT / "data-cache" / "ote35_paths.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    df = m25.view(pd.read_pickle(ROOT / "data-cache/ote25_rows_detail.pkl"), "79")
    df = df[df.tr4h].sort_values("t").reset_index(drop=True)
    rows = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            W = m19.world(D, side)
            P = m21.prepare(W)
            dk = P["P20"]["P19"]["dk"]
            q = df[(df.sym == sym) & (df.side == side)]
            for _, x in q.iterrows():
                f = int(np.searchsorted(W["t"], x.t))
                e, stop, X = side * x.px_e, side * x.px_stop, side * x.px_X
                tg = m21.targets(W, P, f, e, X, dk[f])
                end = f
                while end < len(W["c"]) and not (955 <= W["min"][end] < 1200):
                    end += 1
                a = max(f - 40, 0)
                rows.append(dict(sym=sym, side=side, t=int(x.t), day=x.day, conf=int(x.conf), e=e, stop=stop, A=x.A5,
                                 liq=[float(v) for v in tg], f0=f - a, t5=W["t"][a:end + 1] // 300_000,
                                 h=W["h"][a:end + 1].copy(), l=W["l"][a:end + 1].copy(), c=W["c"][a:end + 1].copy()))
        print(f"  {sym}: paths ready", flush=True)
    out = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
    out.to_pickle(p)
    return out


def swing_lows(x, f0=None):
    """Confirmed 5m swing lows along the path: for every minute — the last low with 2 higher bars on each side."""
    t5, l = x.t5, x.l
    b_id, inv = np.unique(t5, return_inverse=True)
    bl = np.full(len(b_id), np.inf); np.minimum.at(bl, inv, l)
    last_min = np.zeros(len(b_id), int); np.maximum.at(last_min, inv, np.arange(len(l)))
    conf = np.full(len(l), -np.inf)
    cur = -np.inf
    piv_at = {}
    b_start = inv[f0] if f0 is not None else 2                   # only swings formed after the entry
    for b in range(max(2, b_start), len(b_id) - 2):
        if bl[b] < bl[b - 1] and bl[b] < bl[b - 2] and bl[b] < bl[b + 1] and bl[b] < bl[b + 2]:
            piv_at[last_min[b + 2]] = bl[b]                      # confirmed after bar b+2 closes
    for k in range(len(l)):
        if k - 1 in piv_at:
            cur = piv_at[k - 1]
        conf[k] = cur
    return conf


def run(x, exits, trail=None, be_at=None):
    """exits: list of (price, share). Returns the result in R (before costs) and the maximum favourable excursion in R."""
    e, R, A = x.e, x.e - x.stop, x.A
    h, l, c, f = x.h, x.l, x.c, x.f0
    stop = x.stop
    left, res, k_ex, mfe, be_on = 1.0, 0.0, 0, 0.0, False
    sw = swing_lows(x, f) if trail == "swing" else None
    hi = e
    for k in range(f, len(c)):
        if l[k] <= stop:
            fill = min(stop, c[k - 1]) if k > f else stop        # a stop above the market fills at market, not at the stop
            return res + left * (fill - e) / R, mfe
        if k > f:
            mfe = max(mfe, (h[k] - e) / R)
            while k_ex < len(exits) and h[k] >= exits[k_ex][0]:
                frac = 1.0 if k_ex == len(exits) - 1 else exits[k_ex][1]
                part = min(left, frac)
                res += part * (exits[k_ex][0] - e) / R
                left -= part
                k_ex += 1
                if k_ex == 1 and len(exits) > 1:
                    be_on = True
                if left <= 1e-9:
                    return res, mfe
        # stop updates — effective from the next minute
        hi = max(hi, h[k])
        if be_at is not None and hi >= e + be_at * R:
            be_on = True
        new = stop
        if be_on:
            new = max(new, e)
        if trail == "swing" and be_on and np.isfinite(sw[k]) and sw[k] > e - R:
            new = max(new, sw[k] - 0.1 * A)
        if trail == "atr" and be_on:
            new = max(new, hi - 2 * A)
        if trail == "steps":
            n = int(np.floor((hi - e) / R))
            if n >= 2:
                new = max(new, e + (n - 1) * R)
        stop = new
    return res + left * (c[-1] - e) / R, mfe


def risk_of(x, mode):
    return {"conf": {1: 0.25, 2: 0.5}.get(x.conf, 0.75), "0.25": 0.25, "0.5": 0.5, "0.75": 0.75}[mode]


def target_R(risk):
    return float(np.clip(1.5 / risk, 3, 10))


def liq_exits(x):
    R = x.e - x.stop
    lv = [v for v in x.liq if (v - x.e) / R >= 1.0 and (v - x.e) / R <= 10]
    lv = lv[:3]
    if not lv:
        return [(x.e + 3 * R, 1.0)]
    fr = {1: [1.0], 2: [0.5, 1.0], 3: [0.5, 0.5, 1.0]}[len(lv)]
    return list(zip(lv, fr))


def fixed_exits(x, grid):
    R = x.e - x.stop
    fr = {1: [1.0], 2: [0.5, 1.0], 3: [0.5, 0.5, 1.0]}[len(grid)]
    return [(x.e + g * R, f) for g, f in zip(grid, fr)]


def account(T, name):
    """T: DataFrame with columns t, day, sym, r (R after costs), risk (%). $25K account, no compounding."""
    T = T.sort_values("t")
    usd = T.r * T.risk / 100 * ACC
    eq = ACC + usd.cumsum()
    dd = (eq / np.maximum.accumulate(np.maximum(eq, ACC)) - 1).min() * 100
    daily = usd.groupby(pd.to_datetime(T.t, unit="ms").dt.normalize()).sum()
    idx = pd.date_range(daily.index.min(), daily.index.max(), freq="B")
    d = daily.reindex(idx, fill_value=0.0) / ACC
    sh = d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else 0
    st = m22.daystat(T, T.r.to_numpy())
    streak, cur = 0, 0
    for v in T.r:
        cur = cur + 1 if v < 0 else 0
        streak = max(streak, cur)
    big = np.mean(T.r * T.risk >= 1.5)
    yrs = pd.to_datetime(T.t, unit="ms").dt.year
    by = " ".join(f"{y}:{usd[yrs == y].sum() / ACC * 100:+.0f}%" for y in sorted(yrs.unique()))
    return (f"  {name:<44} {m22.cell(st):>13}  win {np.mean(T.r > 0):4.0%}  ≥1.5% {big:4.0%}  total {usd.sum() / ACC * 100:+6.1f}%  "
            f"drawdown {dd:6.1f}%  Sharpe {sh:+.2f}  streak {streak:>2} | {by}")


if __name__ == "__main__":
    X = trades()
    print(f"trades: {len(X)} (NQ {sum(X.sym == 'NQ')}, ES {sum(X.sym == 'ES')}) · 1.4 a week · $25,000 account")
    cost = lambda x: BP * 1e-4 * abs(x.e) / (x.e - x.stop)

    def table(title, fn):
        print(f"\n== {title}")
        for mode, mname in (("conf", "confluence-based risk 0.25/0.5/0.75%"), ("0.25", "risk 0.25%"), ("0.5", "risk 0.5%"), ("0.75", "risk 0.75%")):
            rows = []
            for _, x in X.iterrows():
                rk = risk_of(x, mode)
                r, _ = fn(x, rk)
                rows.append(dict(t=x.t, day=x.day, sym=x.sym, risk=rk, r=r - cost(x)))
            print(account(pd.DataFrame(rows), mname))

    table("BASE · model 25 as is: 2R target, no break-even", lambda x, rk: run(x, [(x.e + 2 * (x.e - x.stop), 1.0)]))
    for tgn, tgf in (("target 1.5%÷risk (3–10R)", lambda x, rk: target_R(rk)), ("10R target", lambda x, rk: 10.0)):
        for vn, kw in (("B0 no trailing", {}), ("T1 BE +1R, trail behind 5m swings", dict(trail="swing", be_at=1.0)),
                       ("T2 BE +1.5R, trail 2×ATR(5m)", dict(trail="atr", be_at=1.5)), ("T3 1R steps", dict(trail="steps"))):
            table(f"TEST 1 · {tgn} · {vn}", lambda x, rk, tgf=tgf, kw=kw: run(x, [(x.e + tgf(x, rk) * (x.e - x.stop), 1.0)], **kw))
    for grid in ((2, 5), (2, 4, 8), (3, 6, 10)):
        table(f"TEST 2 · partial targets {'/'.join(f'{g}R' for g in grid)} (break-even after the first)",
              lambda x, rk, grid=grid: run(x, fixed_exits(x, grid)))
    table("TEST 2 · partial targets by liquidity (up to 3 levels, 1–10R)", lambda x, rk: run(x, liq_exits(x)))
    nl = X.apply(lambda x: len(liq_exits(x)), axis=1)
    R_liq = X.apply(lambda x: (liq_exits(x)[-1][0] - x.e) / (x.e - x.stop), axis=1)
    print(f"  liquidity levels per trade: {nl.value_counts().sort_index().to_dict()} · median farthest target {R_liq.median():.1f}R")
