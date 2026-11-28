"""
Сводная таблица всех моделей в одном формате: python summary.py [--from 2025-01-01]

Внутридневные модели: WR, EV (R на сделку), PF и Sharpe по дневному P&L в R; издержки CME 0.4 б.п. и CFD 1.0 б.п. за круг.
Дневные портфели: Sharpe, CAGR, просадка, доля прибыльных месяцев и средний месяц; фьючерсы против CFD
(CFD = те же позиции + годовая плата брокеру за удержание).
"""
import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import pandas as pd  # noqa: E402

from qm.stats import COSTS, daily_stats, stats  # noqa: E402


def load(rel):
    spec = importlib.util.spec_from_file_location(rel.replace("/", "_"), ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def intraday(start):
    m25, m39, m41 = load("models/25-ote-impulse/model.py"), load("models/39-va-acceptance/model.py"), load("models/41-vwap-trend-pullback/model.py")
    T25 = m25.trades()
    rows = [("25", "OTE 0.618 impulse + PD-array confluence", "NQ, ES · 1m", T25[T25.trend4h]),
            ("39", "Value area acceptance", "NQ · 1m", m39.trades("NQ")),
            ("41", "VWAP trend pullback", "NQ, ES · 1m", pd.concat([m41.trades(s) for s in ("NQ", "ES")]))]
    print(f"\nВнутри дня, с {start}:")
    print("| # | Модель | Рынок | Сделок | В неделю | WR | PF | Sharpe | EV до издержек | EV после: CME | EV после: CFD |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for k, name, mk, T in rows:
        g, a, b = stats(T, 0.0, start), stats(T, COSTS["CME"], start), stats(T, COSTS["CFD"], start)
        print(f"| {k} | {name} | {mk} | {a['n']} | {a['per_week']:.1f} | {a['wr']:.0%} | {a['pf']:.2f} | {a['sharpe']:.2f} "
              f"| {g['ev']:+.2f}R | {a['ev']:+.2f}R | {b['ev']:+.2f}R |")


def portfolios(start):
    from qm.portfolio import backtest, build_data
    from qm.universe import INDEX
    out = []
    m01 = load("models/01-macro-regime/model.py")
    S, ext = m01.macro_series()
    days, close, F, strats = m01.strategies("^NDX", S, ext)
    a = next(i for i, d in enumerate(days) if d >= "2008-01-02")
    fn = strats["Тренд + макро-фильтр (счёт ≥ 0)"]
    d01 = days[a + 1:]
    out.append(("01", "Macro regime filter (trend + macro)", "Nasdaq-100 · 1D",
                daily_stats(m01.daily_returns(close, fn, a, len(days)), d01, start),
                daily_stats(m01.daily_returns(close, fn, a, len(days), markup=0.025), d01, start)))
    D = build_data(INDEX, "2000-01-01")
    kw = dict(strategy="sma", sma_n=200, fixed=True, only="NQ", rebal=1)
    out.append(("09", "NQ SMA200 trend filter", "NQ · 1D", daily_stats(backtest(D, markup=0, **kw)["ret"], D["dates"], start),
                daily_stats(backtest(D, **kw)["ret"], D["dates"], start)))
    m10 = load("models/10-cfd-risk-parity/model.py")
    D10 = build_data(m10.ALL, "2004-01-01")
    out.append(("10", "Risk parity + SMA200", "21 markets · 1D", daily_stats(backtest(D10, strategy="rpsma", markup=0)["ret"], D10["dates"], start),
                daily_stats(backtest(D10, strategy="rpsma")["ret"], D10["dates"], start)))
    m11 = load("models/11-model-e/model_e.py")
    D11 = build_data(m11.ASSETS, "2004-01-01")
    out.append(("11", "Model E: risk parity + SMA200", "7 indices + gold, silver · 1D",
                daily_stats(backtest(D11, **m11.RULES, markup=0)["ret"], D11["dates"], start),
                daily_stats(backtest(D11, **m11.RULES)["ret"], D11["dates"], start)))
    print(f"\nДневные портфели, с {start}:")
    print("| # | Модель | Рынок | Sharpe | WR (мес.) | EV (мес.) | Max DD | После издержек: фьючерсы | CFD |")
    print("|---|---|---|---|---|---|---|---|---|")
    for k, name, mk, f, c in out:
        print(f"| {k} | {name} | {mk} | {f['sharpe']:.2f} | {f['wr']:.0%} | {f['ev']:+.2%} | {f['max_dd']:.1%} "
              f"| {f['cagr']:+.1%}/год · Sharpe {f['sharpe']:.2f} | {c['cagr']:+.1%}/год · Sharpe {c['sharpe']:.2f} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2025-01-01")
    s = ap.parse_args().start
    intraday(s)
    portfolios(s)
