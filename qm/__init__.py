"""
qm — quant models: общий код для всех моделей на Python.

    qm.data       загрузка цен (Yahoo) и ставок (FRED) с кэшем в data-cache/
    qm.risk       метрики доходности и риска: волатильность, Sharpe, просадка, VaR, CVaR, Монте-Карло
    qm.portfolio  движок портфеля: сигналы (тренд, керри, risk parity, SMA), размер по волатильности, издержки
    qm.universe   списки рынков
    qm.intraday   время NY для минутных данных
    qm.duka       минутки NQ / ES (Dukascopy NAS100 / US500) с кэшем
    qm.ict        ATR и базовые расчёты внутри дня
    qm.ote        старшие ТФ, фракталы, PD-массивы (FVG / OB / RB), тренд 4H — для модели 25
    qm.stats      единая статистика сделок: WR, EV, PF, Sharpe, просадка, издержки CME / CFD
"""
import sys

# консоль Windows по умолчанию не в UTF-8 и падает на русском тексте — переключаем вывод
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")
