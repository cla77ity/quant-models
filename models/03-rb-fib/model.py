"""
03 · RB + Fibonacci (strategy per spec).   Run:  python models/03-rb-fib/model.py

5m rejection block (long wick ≥ 50% of the candle and ≥ 0.5 ATR) in context (liquidity sweep / 15m OB-FVG / key open),
Fibonacci from the RB wick to the impulse extreme ≥ 2 ATR, limit at the RB open while it is inside OTE 0.62–0.79, stop beyond the wick, 5R.
Comparison: without the Fibonacci filter and with entry at the RB midpoint (CE). Indices (QQQ/SPY = NQ/ES, CME costs) and 10 stocks (2 bp costs).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qm.intraday import klines  # noqa: E402
from qm.setups import RBFib, drive, pick, risk_rules, stat  # noqa: E402

INDEX, STOCKS = ["QQQ", "SPY"], ["IWM", "SMH", "NVDA", "AAPL", "MSFT", "META", "AMZN", "GOOGL", "TSLA", "AVGO"]
VARIANTS = {"fib": ("with OTE Fibonacci", {}), "nofib": ("without Fibonacci", dict(fibLo=0, fibHi=1, impATR=0)), "ce": ("with Fibonacci, CE entry", dict(entryAt="ce"))}

if __name__ == "__main__":
    sigs = {k: [] for k in VARIANTS}
    for sym in INDEX + STOCKS:
        k15, k5 = klines(sym, "15m"), klines(sym, "5m")
        if len(k5["t"]) < 3000:
            continue
        base = dict(cost=0.00004 if sym in INDEX else 0.0002, rth=sym not in INDEX)
        strats = {k: RBFib(k15, k5, **base, **opts) for k, (_, opts) in VARIANTS.items()}
        drive(k15, k5, list(strats.values()))                 # one ICT-engine pass for all variants
        for k, s in strats.items():
            for cd in s.out:
                cd["sym"], cd["group"] = sym, "idx" if sym in INDEX else "stk"
                sigs[k].append(cd)
        print(f"{sym}: {len(strats['fib'].out)} orders (with Fibonacci)")

    for group, gname in [("idx", "Indices (NQ/ES)"), ("stk", "Stocks and ETFs")]:
        print(f"\n================ {gname}")
        for k, (label, _) in VARIANTS.items():
            g = [s for s in sigs[k] if s["group"] == group]
            for T in [5, 3, 2, "pool"]:
                tr = lambda f=lambda s: True: pick(g, T, f)
                b = sorted([x for sym in dict.fromkeys(s["sym"] for s in g) for x in risk_rules(tr(lambda s, sym=sym: s["sym"] == sym))], key=lambda s: s["fillT"])
                for name, lst in [("all filled", tr()), ("with the trend", tr(lambda s: s["trend"])), ("BOT (trend + ≤3 a day + stop after 2 losses)", b)]:
                    st = stat([x["res"] for x in lst], win_cut=0)
                    if st:
                        print(f"  {('pool' if T == 'pool' else f'{T}R'):<4} {label} · {name:<48} n={st['n']:>5} win {st['win']:.0f}%  {st['avgR']:+.2f}R  t {st['t']:+.1f}  total {st['sumR']:+.0f}R  DD {st['maxDD']:.0f}R")
