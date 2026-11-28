"""
05 · OTE "top / bottom tick".   Run:  python models/05-ote-tick/model.py [--stocks]

Rules (fixed before the test): a 4-hour trend wave ≥ 3 ATR → required 15m RB/OB/FVG CE at the
0.62 / 0.705 / 0.79 level (tolerance 0.15 ATR) + discount + one more confluence (second CE / 00:00-09:30-10:00 open /
untaken lows before the level). Limit at the shallowest level; during 9:30–10:00 only after a 5m trigger. Stop beyond the wave
start, target 5R, break-even after the internal high is taken. Bot: ≤ 3 trades a day, stop after 2 losses, trend trades only.

Checks: slices, a shift of every rule (robustness), random entries, Monte Carlo; --stocks — the same rules on 10 stocks.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm.intraday import klines  # noqa: E402
from qm.setups import OTE, bot, drive, fmt, monte_carlo, pick, random_baseline, stat  # noqa: E402

ROBUST = [(f"CE↔level tolerance {x}×ATR (base 0.15)", dict(tolATR=x)) for x in (0.05, 0.1, 0.25, 0.4)] + \
         [(f"at least {x} confluences (base 3)", dict(minConf=x)) for x in (2, 4)] + \
         [("conservative entry everywhere", dict(mode="cons")), ("stop always beyond the pivot", dict(stopMode="pivot")), ("stop always beyond 0.79", dict(stopMode="79"))] + \
         [(f"wave ≥ {x}×ATR (base 3)", dict(legATR=x)) for x in (2, 4)] + \
         [("levels 0.62 and 0.705 only", dict(levels=(0.62, 0.705))), ("levels 0.5–0.79", dict(levels=(0.5, 0.62, 0.705, 0.79)))]


def session(m):
    return "Asia (18:00–02:00)" if m >= 1080 or m < 120 else "London (02:00–07:00)" if m < 420 else "New York (07:00–16:45)"


if __name__ == "__main__":
    data, base, rob = {}, [], {nm: [] for nm, _ in ROBUST}
    for sym in ["QQQ", "SPY"]:
        k15, k5 = klines(sym, "15m"), klines(sym, "5m")
        data[sym] = (k15, k5)
        main, variants = OTE(k15, k5), {nm: OTE(k15, k5, **o) for nm, o in ROBUST}
        drive(k15, k5, [main, *variants.values()])
        for s in main.out: s["sym"] = sym; base.append(s)
        for nm, st in variants.items():
            for s in st.out: s["sym"] = sym; rob[nm].append(s)

    S = lambda lst: stat([x["res"] for x in lst])
    B = bot(pick(base))
    rows = [("all filled", pick(base)), ("against the trend", pick(base, "5|ih", lambda s: not s["trend"])), ("with the trend", pick(base, "5|ih", lambda s: s["trend"])),
            ("BOT", B), ("BOT before costs", [dict(x, res=x["res"] + 0.00004 * x["entry"] / x["R"]) for x in B]),
            ("NQ", [x for x in B if x["sym"] == "QQQ"]), ("ES", [x for x in B if x["sym"] == "SPY"])]
    rows += [(f"entry at {lv}", [x for x in B if x["lv"] == lv]) for lv in (0.62, 0.705, 0.79)]
    rows += [(nm, [x for x in B if k in x["kinds"]]) for k, nm in [("stack", "has a second CE"), ("open", "has a key open"), ("liq", "has liquidity before the level")]]
    rows += [(sn, [x for x in B if session(x["min"]) == sn]) for sn in ("Asia (18:00–02:00)", "London (02:00–07:00)", "New York (07:00–16:45)")]
    rows += [(f"exit {T}|{be}", bot(pick(base, f"{T}|{be}"))) for T in (2, 3, 5, "leg") for be in ("none", "1R", "ih")]
    print("== OTE on NQ/ES")
    for name, lst in rows:
        print(f"  {name:<34} {fmt(S(lst))}")

    print("\n== Robustness (bot)")
    for nm, _ in ROBUST:
        s = S(bot(pick(rob[nm])))
        print(f"  {nm:<40} " + (f"n={s['n']:>4} {s['avgR']:+.2f}R  t {s['t']:+.1f}  DD {s['maxDD']:.1f}R" if s else "too few trades"))

    a = S(B)
    rnd = random_baseline(data, B, 300)
    mc = monte_carlo([x["res"] for x in B])
    print(f"\n== Random entries (300): 5/50/95% = {rnd[15]:+.2f} / {rnd[150]:+.2f} / {rnd[285]:+.2f}R; model {a['avgR']:+.2f}R; "
          f"random is no worse than the model in {sum(x >= a['avgR'] for x in rnd) / len(rnd):.0%}")
    print(f"== Monte Carlo: total ≤ 0 in {mc['pLoss']:.0%}; total 5/50/95% = {mc['sum5']:+.0f} / {mc['sum50']:+.0f} / {mc['sum95']:+.0f}R; "
          f"drawdown median {mc['dd50']:.1f}R, worst 5% {mc['dd5']:.1f}R; losing streak median {mc['streak50']}, 95% — {mc['streak95']}")

    if "--stocks" in sys.argv:
        print("\n== The same rules on 10 stocks (US hours, 2 bp costs)")
        st_sigs = []
        for sym in ["IWM", "SMH", "NVDA", "AAPL", "MSFT", "META", "AMZN", "GOOGL", "TSLA", "AVGO"]:
            k15, k5 = klines(sym, "15m"), klines(sym, "5m")
            if len(k5["t"]) < 3000:
                continue
            s = OTE(k15, k5, rth=True, cost=0.0002)
            drive(k15, k5, [s])
            for x in s.out: x["sym"] = sym; st_sigs.append(x)
        SB = bot(pick(st_sigs))
        print(f"  bot, all trades                    {fmt(S(SB))}")
        print(f"  key open near the entry            {fmt(S([x for x in SB if 'open' in x['kinds']]))}")
