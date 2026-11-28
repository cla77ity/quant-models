"""
39 · Принятие за вчерашней зоной стоимости (value area acceptance). NQ, 1m (Dukascopy), 2023–2026.
Запуск:  python models/39-va-acceptance/model.py

Профиль вчерашней основной сессии 9:30–16:00 NY (шаг 5 пунктов, VA = 70% объёма) → VAH / VAL.
Лонг (шорт зеркально у VAL), входы 9:35–11:00:
    сигнал   две 5-минутки подряд закрылись выше VAH (проверка на закрытии каждой 5m)
    фильтр   дельта сигнальной минутки в сторону сделки (прокси: объём × (2·(c − l)/(h − l) − 1))
    вход     по закрытию сигнальной минутки
    стоп     лой последних 10 минут − 0.1·ATR(1m), не меньше 0.02% цены
    выход    тейк 2R или по времени 11:30; одна сделка на сторону в день
Стоп и тейк в одной минутке = стоп. На ES та же логика в 2025–26 отрицательна, поэтому модель — только для NQ.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka  # noqa: E402
from qm.stats import report  # noqa: E402

STEP = {"NQ": 5.0, "ES": 1.0}
E0, E1, TX = 575, 660, 690


def value_area(tp, vv, step):
    b = np.floor(tp / step).astype(np.int64)
    u, inv = np.unique(b, return_inverse=True)
    vol = np.bincount(inv, vv)
    order = np.argsort(-vol)
    va = u[order[: np.searchsorted(np.cumsum(vol[order]) / vol.sum(), .7) + 1]]
    return va.min() * step, (va.max() + 1) * step


def walk(h, l, c, i, d, stop, tgt, end):
    R = (c[i] - stop) * d
    for k in range(i + 1, end + 1):
        if (l[k] <= stop) if d > 0 else (h[k] >= stop):
            return -1.0
        if (h[k] >= tgt) if d > 0 else (l[k] <= tgt):
            return (tgt - c[i]) * d / R
    return (c[end] - c[i]) * d / R


def trades(sym="NQ"):
    D = duka.load(sym)
    h, l, c, v, mins, atr, t = D["h"], D["l"], D["c"], D["v"], D["min"], D["atr"], D["t"]
    rng = np.where(h > l, h - l, np.nan)
    delta = v * np.nan_to_num(2 * (c - l) / rng - 1)
    rows, prev = [], None
    for i0 in np.flatnonzero(mins == 570):
        end = i0 + 389
        if end >= len(c) or mins[end] != 959:
            prev = None
            continue
        s = slice(i0, end + 1)
        today = value_area((h[s] + l[s] + c[s]) / 3, np.maximum(v[s], 1e-9), STEP[sym])
        if prev is not None:
            val, vah = prev
            used = set()
            for k in range(i0 + 9, i0 + (E1 - 570) + 1):
                j = k - i0
                if j % 5 != 4 or not np.isfinite(atr[k]):
                    continue
                lo10, hi10 = l[k - 9:k + 1].min(), h[k - 9:k + 1].max()
                for d, ok, stop in ((1, c[k - 5] > vah and c[k] > vah, lo10 - .1 * atr[k]),
                                    (-1, c[k - 5] < val and c[k] < val, hi10 + .1 * atr[k])):
                    if not ok or d in used:
                        continue
                    used.add(d)
                    R = (c[k] - stop) * d
                    if R < 2e-4 * c[k] or delta[k] * d <= 0:
                        continue
                    rows.append(dict(sym=sym, t=int(t[k]), side=d, risk_bp=R / c[k] * 1e4,
                                     r=walk(h, l, c, k, d, stop, c[k] + 2 * R * d, min(i0 + TX - 570, end))))
        prev = today
    return pd.DataFrame(rows)


if __name__ == "__main__":
    T = trades("NQ")
    report("Принятие за вчерашней VA · NQ · дельта по сделке · 2R", T)
    report("  только лонги", T[T.side > 0])
    report("  только шорты", T[T.side < 0])
