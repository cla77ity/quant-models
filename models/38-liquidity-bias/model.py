"""
38 · Liquidity bias: which liquidity is already swept by 9:30 NY and which is still waiting. NQ and ES, 1m Dukascopy, 2023–2026.
Run:  python models/38-liquidity-bias/model.py

Morning liquidity pools (New York time):
    PDH / PDL — high and low of yesterday's regular session 9:30–16:00;
    Asia — high and low of 20:00–00:00; London — high and low of 02:00–05:00.
A pool is "swept" if price traded through it before 9:29 after it formed (PDH/PDL — from 16:00, Asia — from 00:00,
London — from 05:00). The rest are "live".
Biases (fixed in advance):
    L1 swept side — only lower pools swept (at least one) → long: price goes for the upper liquidity;
       only upper → short; both sides or none → no bias;
    L2 PDH/PDL — the same, using yesterday's high and low only;
    L3 nearest live pool — bias toward the nearest unswept pool;
    L4 more live pools — toward the side with more live pools (of 3 above and 3 below).
Tests:
    who goes first — during 9:30–16:00 does price first touch the nearest live pool with the bias or against it? (the main test
    of "price seeks liquidity"); plus the AM and full-day move with the bias;
    model 25 with the "BE +1.5R, 2×ATR trail, 4R target" exit — trades with the bias only.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BIAS = ["L1 swept side", "L2 PDH/PDL", "L3 nearest live pool", "L4 more live pools"]


def days(sym):
    p = ROOT / "data-cache" / f"liq38_{sym}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    D = duka.load(sym)
    h, l, c, mins, t = D["h"], D["l"], D["c"], D["min"], D["t"]
    opens = np.flatnonzero(mins == 570)
    rows, prev = [], None
    for i0 in opens:
        end = i0 + 389
        if end >= len(c) or mins[end] != 959 or i0 < 1:
            prev = None
            continue
        if prev is not None and 0 < i0 - prev < 4 * 1440:
            pe = prev + 389
            PDH, PDL = h[prev:pe + 1].max(), l[prev:pe + 1].min()
            on = np.arange(pe + 1, i0)
            m_on = mins[on]
            asia = on[(m_on >= 1200) & (m_on < 1440)]
            lon = on[(m_on >= 120) & (m_on < 300)]
            if len(asia) < 60 or len(lon) < 60:
                prev = i0
                continue
            AH, AL = h[asia].max(), l[asia].min()
            LH, LL = h[lon].max(), l[lon].min()
            after = lambda idx: on[on > idx[-1]]
            pools = {"PDH": (PDH, 1, on), "PDL": (PDL, -1, on), "AsiaH": (AH, 1, after(asia)), "AsiaL": (AL, -1, after(asia)),
                     "LonH": (LH, 1, after(lon)), "LonL": (LL, -1, after(lon))}
            P0 = c[i0 - 1]
            taken = {}
            for k, (lv, sd, win) in pools.items():
                if not len(win):
                    taken[k] = False
                elif sd > 0:
                    taken[k] = bool(h[win].max() > lv)
                else:
                    taken[k] = bool(l[win].min() < lv)
            live_up = [pools[k][0] for k in ("PDH", "AsiaH", "LonH") if not taken[k] and pools[k][0] > P0]
            live_dn = [pools[k][0] for k in ("PDL", "AsiaL", "LonL") if not taken[k] and pools[k][0] < P0]
            up_sw = any(taken[k] for k in ("PDH", "AsiaH", "LonH"))
            dn_sw = any(taken[k] for k in ("PDL", "AsiaL", "LonL"))
            b1 = 1 if dn_sw and not up_sw else -1 if up_sw and not dn_sw else 0
            b2 = 1 if taken["PDL"] and not taken["PDH"] else -1 if taken["PDH"] and not taken["PDL"] else 0
            nu = min(live_up) if live_up else None
            nd = max(live_dn) if live_dn else None
            if nu is not None and nd is not None:
                b3 = 1 if nu - P0 < P0 - nd else -1
            else:
                b3 = 1 if nu is not None else -1 if nd is not None else 0
            b4 = int(np.sign(len(live_up) - len(live_dn)))
            # who goes first: the nearest live pool above or below (during 9:30–16:00)
            first = 0
            if nu is not None and nd is not None:
                s = slice(i0, end + 1)
                ku = np.flatnonzero(h[s] >= nu); kd = np.flatnonzero(l[s] <= nd)
                tu = ku[0] if len(ku) else 10**9; td = kd[0] if len(kd) else 10**9
                first = 1 if tu < td else -1 if td < tu else 0
            nyd = pd.Timestamp(int(t[i0]), unit="ms", tz="UTC").tz_convert("America/New_York").strftime("%Y-%m-%d")
            rows.append({"sym": sym, "t": int(t[i0]), "nyd": nyd, "P0": P0, "first": first,
                         "am": (c[i0 + 89] / P0 - 1) * 1e4, "day": (c[end] / P0 - 1) * 1e4,
                         "n_up": len(live_up), "n_dn": len(live_dn), **{f"sw_{k}": v for k, v in taken.items()},
                         BIAS[0]: b1, BIAS[1]: b2, BIAS[2]: b3, BIAS[3]: b4})
        prev = i0
    df = pd.DataFrame(rows)
    df.to_pickle(p)
    return df


def tt(x):
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


if __name__ == "__main__":
    L = pd.concat([days(s) for s in ("NQ", "ES")])
    SP = pd.Timestamp("2025-01-01", tz="UTC").value // 10**6
    q = L[L.t >= SP]
    print("== How often pools are swept by 9:30 (2025–26):",
          {k[3:]: f"{q[k].mean():.0%}" for k in q.columns if k.startswith("sw_")})
    print("\n== Session vs the liquidity bias (2025–26) · \"pool with the bias taken first\" — among days with live pools on both sides")
    for sym in ("NQ", "ES"):
        z0 = q[q.sym == sym]
        for b in BIAS:
            z = z0[z0[b] != 0]
            s = z[b].to_numpy()
            f = z[z["first"] != 0]
            hit = np.mean(f["first"] == f[b]) if len(f) else np.nan
            am, dy = s * z.am.to_numpy(), s * z.day.to_numpy()
            print(f"  {sym} {b:<24} {len(z) / len(z0):4.0%} days | pool with the bias taken first {hit:.0%} (n {len(f)}) | "
                  f"AM {am.mean():+5.1f} bp (t {tt(am):+.1f}) | day {dy.mean():+5.1f} (t {tt(dy):+.1f})")
        f = z0[z0["first"] != 0]
        print(f"  {sym} reference: the upper pool is taken first on {np.mean(f['first'] > 0):.0%} of days (the market rose — this is the baseline)")

    # model 25
    s = importlib.util.spec_from_file_location("m36", ROOT / "models/36-ote-neutral-1m/model.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    m35 = m.m35
    X = m.paths(m.entries()); X = X[(X.e - X.stop > 0) & (X.model == "25")].reset_index(drop=True)
    X["nyd"] = pd.to_datetime(X.t, unit="ms", utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    X = X.merge(L[["sym", "nyd"] + BIAS], on=["sym", "nyd"], how="left").fillna({b: 0 for b in BIAS})
    cost = (m35.BP * 1e-4 * X.e.abs() / (X.e - X.stop)).to_numpy()
    r = np.array([m35.run(x, [(x.e + 4 * (x.e - x.stop), 1.0)], trail="atr", be_at=1.5)[0] for _, x in X.iterrows()]) - cost
    tr4 = X.tr4h.to_numpy()
    BI = {"4H (current)": tr4, **{b: (X.side == X[b]).to_numpy() for b in BIAS},
          "4H + L1 swept side": tr4 & (X.side == X[BIAS[0]]).to_numpy(),
          "against L1 (control)": (X.side == -X[BIAS[0]]).to_numpy(), "no bias": np.ones(len(X), bool)}
    for per, pm in (("2025–26", (X.t >= SP).to_numpy()), ("2023–26", np.ones(len(X), bool))):
        print(f"\n== Model 25 + BE 1.5R + 2×ATR trail + 4R target · {per}")
        weeks = (X[pm].t.max() - X[pm].t.min()) / 1000 / 86400 / 7
        for bn, bm in BI.items():
            mk = pm & bm; z = X[mk]
            T = pd.DataFrame(dict(t=z.t, day=z.day, sym=z.sym, risk=0.5, r=r[mk]))
            print(m35.account(T, f"{bn} ({mk.sum() / weeks:.1f}/wk)").split(" | ")[0] + "  ·  "
                  + " | ".join(f"{s_} {r[mk][(z.sym == s_).to_numpy()].mean():+.2f}R" for s_ in ("ES", "NQ")))
