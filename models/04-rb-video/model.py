"""
04 · RB entry model (RBV): wave and Fibonacci first, then a rejection block on the pullback.   Run:  python models/04-rb-video/model.py [--crypto]

Rules: wave = 4-hour swing with the trend ≥ 3 ATR, Fibonacci after the first opposite candle; on the pullback — a 5m RB with its wick in OTE
(≥ 0.62) and its start in discount (≥ 0.5), context (sweep / 15m OB-FVG / 00:00-10:00 open), confirming close.
Limit at the RB start lives 3 candles, stop beyond the wick + 0.1 ATR, target 5R, break-even after the internal high is taken.

Checks: before / after the rules were frozen (10.10.2026), random entries, Monte Carlo, a shift of every parameter,
and with --crypto — BTC/ETH over 2019–2026 (hundreds of thousands of candles, a few minutes).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm.intraday import klines  # noqa: E402
from qm.setups import RBVid, bot, drive, fmt, monte_carlo, pick, random_baseline, stat  # noqa: E402

FROZEN = 1791670800000            # 2026-10-10 22:00 UTC — RBV rules frozen
ROBUST = [("wave ≥ 2 ATR (base 3)", dict(legATR=2)), ("wave ≥ 4 ATR", dict(legATR=4)), ("wick to 0.5 (base 0.62)", dict(oteLo=0.5)),
          ("wick to 0.705", dict(oteLo=0.705)), ("RB wick ≥ 35% (base 50%)", dict(wickPct=0.35)), ("RB wick ≥ 65%", dict(wickPct=0.65)),
          ("limit 1 candle (base 3)", dict(wait=1)), ("limit 6 candles", dict(wait=6)), ("stop without buffer", dict(stopBuf=0)), ("stop + 0.25 ATR", dict(stopBuf=0.25)),
          ("confirmation on the same candle", dict(confirmBars=0)), ("confirmation within 4 candles", dict(confirmBars=4)),
          ("wave within 2 h (base 4 h)", dict(legBars=24)), ("wave within 8 h", dict(legBars=96))]

if __name__ == "__main__":
    data, base, variants = {}, [], {nm: [] for nm, _ in ROBUST}
    for sym in ["QQQ", "SPY"]:
        k15, k5 = klines(sym, "15m"), klines(sym, "5m")
        data[sym] = (k15, k5)
        main = RBVid(k15, k5)
        rob = {nm: RBVid(k15, k5, **o) for nm, o in ROBUST}
        drive(k15, k5, [main, *rob.values()])                   # one engine pass: base + 14 parameter shifts
        for s in main.out: s["sym"] = sym; base.append(s)
        for nm, st in rob.items():
            for s in st.out: s["sym"] = sym; variants[nm].append(s)

    S = lambda lst: stat([x["res"] for x in lst])
    B = bot(pick(base))
    print("== RBV on NQ/ES (bot: trend + ≤3 a day + stop after 2 losses, 5R, BE after the internal high)")
    for name, lst in [("full period", B), ("before the rules froze", [x for x in B if x["fillT"] < FROZEN]), ("AFTER 10.10 — forward test", [x for x in B if x["fillT"] >= FROZEN]),
                      ("  NQ", [x for x in B if x["sym"] == "QQQ"]), ("  ES", [x for x in B if x["sym"] == "SPY"]),
                      ("all filled, no bot filters", pick(base)), ("against the trend (control)", pick(base, "5|ih", lambda s: not s["trend"]))]:
        print(f"  {name:<40} {fmt(S(lst))}")
    for k in ["2|none", "3|none", "5|none", "5|1R", "leg|ih"]:
        print(f"  exit {k:<34} {fmt(S(bot(pick(base, k))))}")

    a = S(B)
    rnd = random_baseline(data, B, 300)
    p_beat = sum(x >= a["avgR"] for x in rnd) / len(rnd)
    mc = monte_carlo([x["res"] for x in B])
    print(f"\n  random entries (300): 5/50/95% = {rnd[15]:+.2f} / {rnd[150]:+.2f} / {rnd[285]:+.2f}R → random is no worse than the model in {p_beat:.0%}")
    print(f"  Monte Carlo: total ≤ 0 in {mc['pLoss']:.0%}; drawdown median {mc['dd50']:.1f}R, worst 5% {mc['dd5']:.1f}R; losing streak 95% — {mc['streak95']}")

    print("\n== Robustness (bot NQ/ES)")
    for nm, _ in ROBUST:
        s = S(bot(pick(variants[nm])))
        print(f"  {nm:<36} {s['avgR']:+.2f}R  t {s['t']:+.1f}  n {s['n']}" if s else f"  {nm:<36} few")

    if "--crypto" in sys.argv:
        print("\n== BTC and ETH (perps, 0.07% round-trip costs)")
        for sym in ["BTC", "ETH"]:
            k15, k5 = klines(sym, "15m"), klines(sym, "5m")
            st = RBVid(k15, k5, cost=0.0007)
            drive(k15, k5, [st], proxy=False)
            for s in st.out: s["sym"] = sym
            cb = bot(pick(st.out))
            print(f"  {sym}: bot {fmt(S(cb))}")
            print(f"  {sym}: before costs {fmt(S([dict(x, res=x['res'] + 0.0007 * x['entry'] / x['R']) for x in cb]))}")
