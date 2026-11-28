"""
36 · Model 25 without bias (both sides every day) and with entries from 1m triggers — with the T1 exit.
Run:  python models/36-ote-neutral-1m/model.py

Entries:
    25 · 5m impulse, limit exactly at 0.618 + ≥ 1 CE confluence, stop under 0.79 (model 25);
    27A · the same 5m impulse and confluence, but entry from a 1m OB/RB in 0.618–0.705: limit at the proximal edge, stop beyond the distal.
Bias:
    4H trend — as in model 25; neutral — every setup both ways, trend not checked;
    counter-trend — only trades the 4H filter would reject (to see what exactly the neutral bias adds).
Exits (from model 35): 2R target; 3R target; T1 — 3R target, break-even at +1R, then the stop trails confirmed 5m swing lows;
T1 with a 10R target. $25,000 account, 0.5% risk per trade, NQ + ES, 2023–2026, 0.25 bp costs.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


m35 = _load("m35_for_36", "models/35-ote25-exits/model.py")
m27 = _load("m27_for_36", "models/27-ote5m-1m-trigger/model.py")
m25, m22, m19 = m35.m25, m35.m22, m35.m19
RISK = 0.5


def entries():
    p = ROOT / "data-cache" / "ote36_entries.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    d25 = m25.view(pd.read_pickle(ROOT / "data-cache/ote25_rows_detail.pkl"), "79")
    a = pd.DataFrame(dict(model="25", sym=d25.sym, side=d25.side, t=d25.t, day=d25.day, tr4h=d25.tr4h.astype(bool),
                          e_w=d25.side * d25.px_e, stop_w=d25.side * d25.px_stop, A=d25.A5))
    m27.NEED_TREND = False
    rs = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            rs += [r for r in m27.collect(m19.world(D, side), sym) if r["variant"] == "A"]
            print(f"  27A · {sym} {'long' if side > 0 else 'short'}: {len(rs)}", flush=True)
    b = pd.DataFrame(rs)
    b = pd.DataFrame(dict(model="27A", sym=b.sym, side=b.side, t=b.t, day=b.day, tr4h=b.tr4h.astype(bool), e_w=b.e_w, stop_w=b.stop_w, A=b.A5))
    out = pd.concat([a, b], ignore_index=True)
    out.to_pickle(p)
    return out


def paths(E):
    p = ROOT / "data-cache" / "ote36_paths.pkl"
    if p.exists():
        return pd.read_pickle(p)
    from qm import duka
    rows = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            W = m19.world(D, side)
            for _, x in E[(E.sym == sym) & (E.side == side)].iterrows():
                f = int(np.searchsorted(W["t"], x.t))
                end = f
                while end < len(W["c"]) and not (955 <= W["min"][end] < 1200):
                    end += 1
                a = max(f - 40, 0)
                rows.append(dict(x.to_dict(), e=x.e_w, stop=x.stop_w, f0=f - a, t5=W["t"][a:end + 1] // 300_000,
                                 h=W["h"][a:end + 1].copy(), l=W["l"][a:end + 1].copy(), c=W["c"][a:end + 1].copy()))
    out = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
    out.to_pickle(p)
    return out


EXITS = {
    "2R target": lambda x: m35.run(x, [(x.e + 2 * (x.e - x.stop), 1.0)]),
    "3R target": lambda x: m35.run(x, [(x.e + 3 * (x.e - x.stop), 1.0)]),
    "T1 3R target (BE +1R, 5m swings)": lambda x: m35.run(x, [(x.e + 3 * (x.e - x.stop), 1.0)], trail="swing", be_at=1.0),
    "T1 10R target": lambda x: m35.run(x, [(x.e + 10 * (x.e - x.stop), 1.0)], trail="swing", be_at=1.0),
}


if __name__ == "__main__":
    X = paths(entries())
    X = X[(X.e - X.stop) > 0]
    cost = (m35.BP * 1e-4 * X.e.abs() / (X.e - X.stop)).to_numpy()
    res = {k: np.array([f(x)[0] for _, x in X.iterrows()]) - cost for k, f in EXITS.items()}
    wk = (X.t.max() - X.t.min()) / 1000 / 86400 / 7
    SP = m22.SPLIT
    for model in ("25", "27A"):
        for bname, bm in (("4H trend", X.tr4h), ("neutral (both sides)", X.tr4h | ~X.tr4h), ("counter-trend only", ~X.tr4h)):
            mk = (X.model == model) & bm
            q = X[mk]
            print(f"\n== {model} · bias: {bname} · {len(q)} trades · {len(q) / wk:.1f} a week (NQ+ES) · median stop NQ {(q[q.sym == 'NQ'].e - q[q.sym == 'NQ'].stop).median():.1f} pt, ES {(q[q.sym == 'ES'].e - q[q.sym == 'ES'].stop).median():.1f} pt")
            for en, r in res.items():
                T = pd.DataFrame(dict(t=q.t, day=q.day, sym=q.sym, risk=RISK, r=r[mk.to_numpy()]))
                print(m35.account(T, en))
            r = res["T1 3R target (BE +1R, 5m swings)"][mk.to_numpy()]
            parts = []
            for sym in ("NQ", "ES"):
                for per, pm in (("23–24", q.t < SP), ("25–26", q.t >= SP)):
                    sel = ((q.sym == sym) & pm).to_numpy()
                    parts.append(f"{sym} {per}: {r[sel].mean():+.2f}R n={sel.sum()}" if sel.sum() else f"{sym} {per}: —")
            print("    T1 by part: " + " | ".join(parts))
