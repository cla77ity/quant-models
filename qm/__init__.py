"""
qm — quant models: shared code for every model.

    qm.data       price (Yahoo) and rate (FRED) loaders with a cache in data-cache/
    qm.risk       return and risk metrics: volatility, Sharpe, drawdown, VaR, CVaR, Monte Carlo
    qm.portfolio  portfolio engine: signals (trend, carry, risk parity, SMA), volatility sizing, costs
    qm.universe   market lists
    qm.intraday   New York time for intraday data
    qm.duka       NQ / ES 1m bars (Dukascopy NAS100 / US500) with a cache
    qm.ict        ICT engine and ATR
    qm.ote        higher timeframes, fractals, PD arrays (FVG / OB / RB), 4H trend — for model 25
    qm.stats      standard trade statistics: WR, EV, PF, Sharpe, drawdown, CME / CFD costs
"""
import sys

# the Windows console is not UTF-8 by default and fails on non-ASCII output — switch it
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")
