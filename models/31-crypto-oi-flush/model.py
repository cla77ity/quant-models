"""
31 · Open-interest flush (liquidations) → rebound. BTC, ETH, SOL, Binance perps, hourly, since mid-2021.
Run:  python models/31-crypto-oi-flush/model.py

Idea: a sharp price drop during which open interest (OI) also falls sharply is forced
closing of longs (liquidations), not new selling. Once the flush is over nobody is left to sell → rebound.
Mirrored: a sharp rally with falling OI — shorts are flushed → pullback down.
Rules (fixed in advance):
    • hour h: return ≤ −2.5σ (σ — std of hourly returns over 30 days);
    • "flush": the hourly OI change (in coins) ≤ the 5th percentile of its changes over the prior 30 days;
    • market entry at the hour close, exit after 4 / 12 / 24 hours, no stop; 10 bp round-trip costs;
    • control: equally sharp candles where OI did not fall (flush not confirmed).
Periods: 2021-06…2023 and 2024…2026.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import binance_universe as bu  # noqa: E402

SYMS = ("BTC", "ETH", "SOL")
K, PCT, COST = 2.5, 5, 10.0
SPLIT = pd.Timestamp("2024-01-01", tz="UTC").value // 10**6


def hourly(sym):
    p = ROOT / "data-cache" / f"bnu_1h_{sym}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    keys = [k for k in bu._list(f"data/futures/um/monthly/klines/{sym}USDT/1h/") if k.endswith(".zip") and k[-11:-4] >= "2021-05"]
    with ThreadPoolExecutor(12) as ex:
        parts = [bu._csv(b).iloc[:, :6].set_axis(["t", "o", "h", "l", "c", "v"], axis=1) for b in ex.map(lambda k: bu._get(bu.DATA + k), keys) if b]
    df = pd.concat(parts)
    df = df.apply(pd.to_numeric, errors="coerce").dropna().drop_duplicates("t").sort_values("t").reset_index(drop=True)
    df.to_pickle(p)
    return df


def events(sym):
    k = hourly(sym)
    m = bu.metrics(sym)
    m = m.assign(t=(m.t // 3_600_000) * 3_600_000).groupby("t").last()       # OI at the end of the hour
    k = k.set_index("t")
    oi = m["sum_open_interest"].reindex(k.index).to_numpy()                  # last value within the same hour
    df = pd.DataFrame({"c": k["c"].to_numpy(), "oi": oi}, index=k.index)
    df["r"] = np.log(df.c).diff()
    df["sd"] = df.r.rolling(24 * 30, min_periods=24 * 20).std().shift(1)
    df["doi"] = np.log(df.oi).diff()
    df["q"] = df.doi.rolling(24 * 30, min_periods=24 * 20).quantile(PCT / 100).shift(1)
    for H in (4, 12, 24):
        df[f"f{H}"] = np.log(df.c.shift(-H) / df.c)
    rows = []
    for side, cond in ((1, df.r <= -K * df.sd), (-1, df.r >= K * df.sd)):
        e = df[cond & df.sd.notna() & df.q.notna() & df.doi.notna()]
        last = -10**18
        for t, x in e.iterrows():
            if t - last < 12 * 3_600_000:          # one event per 12 hours
                continue
            last = t
            rows.append(dict(sym=sym, t=t, side=side, flush=bool(x.doi <= x.q), day=t // 86_400_000,
                             **{f"R{H}": side * x[f"f{H}"] * 1e4 - COST for H in (4, 12, 24)}))
    return pd.DataFrame(rows)


def st(q, col):
    if len(q) < 20:
        return f"n={len(q):>4}            —"
    g = q.groupby(["sym", "day"])[col].sum()
    t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0
    return f"n={len(q):>4} {q[col].mean():+7.1f} bp (t {t:+.1f}) win {np.mean(q[col] > 0):.0%}"


if __name__ == "__main__":
    E = pd.concat([events(s) for s in SYMS]).dropna()
    print(f"events: {len(E)} (flush confirmed: {E.flush.mean():.0%})")
    for side, nm in ((1, "LONG after a long flush (sharp drop)"), (-1, "SHORT after a short flush (sharp rally)")):
        print(f"\n== {nm} · result net of {COST:.0f} bp")
        for per, pm in (("2021–23", E.t < SPLIT), ("2024–26", E.t >= SPLIT)):
            for lab, fm in (("OI flush", E.flush), ("control (OI did not fall)", ~E.flush)):
                q = E[pm & fm & (E.side == side)]
                print(f"  {per} {lab:<22} " + " | ".join(f"{H}h {st(q, f'R{H}')}" for H in (4, 12, 24)))
        print("  by coin (OI flush, all years, 12h):")
        for s in SYMS:
            q = E[(E.sym == s) & E.flush & (E.side == side)]
            print(f"    {s}: {st(q, 'R12')}")
