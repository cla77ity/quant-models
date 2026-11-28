"""
12 · RBV with evaluation-account risk rules (static 4% drawdown, daily limits) — historical check.
Run from the repository root:  python models/12-rbv-prop-bot/prop_sim.py

What it computes:
    1. RBV in the MT5 version (no volume filters — CFDs only have tick volume) at 0.4 / 0.6 / 0.8 bp costs.
    2. $10K evaluation account: static 4% drawdown (account closed at $9,600), the bot stops at a 1% daily loss
       and a 1% daily gain (15% consistency rule), ≤ 10 trades a day. A start on every day of history:
       share of starts where the account reached +4% before −4%, at different risk per trade.
    3. The same for the series with its mean subtracted (a zero-edge strategy) — the baseline.
Starts overlap and history is only ~7 months: the percentages are rough estimates, not probabilities.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np  # noqa: E402

from qm import ict  # noqa: E402
from qm.intraday import klines, ny  # noqa: E402
from qm.setups import RBVid, bot, drive, pick  # noqa: E402


def by_day(trades):
    """Trades (time, R) → list of CME trading days with their results."""
    keys = ny(np.array([t for t, _ in trades]) + 6 * 3_600_000)[0]
    days, cur, last = [], [], None
    for (t, r), k in zip(trades, keys):
        if k != last and cur:
            days.append(cur); cur = []
        last = k; cur.append(r)
    if cur:
        days.append(cur)
    return days


def account(days, risk, target=0.04, max_dd=0.04, day_stop=0.01, day_cap=0.01, max_trades=10):
    """A start on every day: did we reach +target before −max_dd (static drawdown from the start)?"""
    passed = failed = 0
    med = []
    for s in range(len(days)):
        eq, n = 0.0, 0
        for d in days[s:]:
            n += 1
            day = 0.0
            for r in d[:max_trades]:
                day += r * risk
                if day <= -day_stop or day >= day_cap:              # the bot closes everything and waits for the next day
                    break
            eq += day
            if eq <= -max_dd:
                failed += 1; break
            if eq >= target:
                passed += 1; med.append(n); break
    done = passed + failed
    return (passed / done if done else None), (int(np.median(med)) if med else None), done


if __name__ == "__main__":
    ict.P["volZ"] = ict.P["obVolZ"] = -99                               # as in MT5: no volume filters
    trades = []
    for sym in ["QQQ", "SPY"]:
        k15, k5 = klines(sym, "15m"), klines(sym, "5m")
        st = RBVid(k15, k5)
        drive(k15, k5, [st])
        for x in st.out:
            x["sym"] = sym
        trades += bot(pick(st.out))
    gross = np.array([x["res"] + 0.4e-4 * x["entry"] / x["R"] for x in trades])   # result before costs
    cost1bp = np.array([1e-4 * x["entry"] / x["R"] for x in trades])              # 1 bp as a fraction of R
    print(f"RBV (MT5 version): {len(trades)} trades; 1 bp of costs = {cost1bp.mean():.3f}R per trade")
    for bp in (0.4, 0.6, 0.8):
        net = gross - bp * cost1bp
        print(f"  costs {bp} bp: {net.mean():+.3f}R  t {net.mean() / (net.std(ddof=1) / np.sqrt(len(net))):+.1f}")

    net = gross - 0.6 * cost1bp
    series = sorted(zip([x["fillT"] for x in trades], net))
    days, zero = by_day(series), by_day([(t, r - net.mean()) for t, r in series])
    streak = best = 0
    for _, r in series:                                              # in time order, not "NQ first, then ES"
        streak = streak + 1 if r < -0.25 else 0; best = max(best, streak)
    print(f"\n$10K account at 0.6 bp: longest losing streak {best}")
    for risk in (0.0015, 0.002, 0.0025, 0.0035, 0.005):
        p, med, n = account(days, risk)
        z, _, _ = account(zero, risk)
        print(f"  risk {risk:.2%}: +4% before −4% in {p:.0%} of {n} starts (zero edge {z:.0%}), median {med} trading days")
