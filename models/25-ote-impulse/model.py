"""
25 · OTE 0.618 от 5m-импульса с конфлюенсом PD-массивов. NQ и ES, 1m (Dukascopy), 2023–2026.
Запуск:  python models/25-ote-impulse/model.py

Лонг (шорт зеркально), окно NY AM 9:30–11:00:
    импульс    лой O → хай X по 5m-свечам за последние 4 часа, X − O ≥ 2·ATR(5m); откат начался, 0.618 ещё не задет
    вход       лимит на 0.618 = X − 0.618·(X − O)
    конфлюенс  CE не тронутого FVG / OB / RB на 5m, 15m, 1H или 4H в пределах 0.15·ATR(5m) от уровня (≥ 1 обязательно)
    фильтр     структурный тренд 4H вверх (закрытие выше последнего фрактального хая)
    стоп       0.79 − 0.1·ATR(5m)
    выход      безубыток при +1.5R, далее трейлинг max(с входа) − 2·ATR(5m), тейк 4R, принудительно 15:55
Исполнение по 1m: стоп и тейк в одной минутке = стоп; безубыток и трейлинг действуют со следующей минутки;
стоп выше рынка исполняется по закрытию предыдущей минутки.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from qm import duka, ote  # noqa: E402
from qm.stats import report  # noqa: E402

KZ0, KZ1, LOOK = 570, 660, 48          # 9:30–11:00 NY, импульс в последних 48 свечах 5m
BE_AT, TRAIL_ATR, TP_R = 1.5, 2.0, 4.0


def exit_path(H, L, C, f, end, e, stop, A):
    """Результат сделки в R: безубыток при +BE_AT R, трейлинг TRAIL_ATR·ATR от максимума, тейк TP_R."""
    R = e - stop
    tp, hi, be = e + TP_R * R, e, False
    for k in range(f, end + 1):
        if L[k] <= stop:
            fill = min(stop, C[k - 1]) if k > f else stop
            return (fill - e) / R
        if k > f and H[k] >= tp:
            return TP_R
        hi = max(hi, H[k])
        if hi >= e + BE_AT * R:
            be = True
        if be:
            stop = max(stop, e, hi - TRAIL_ATR * A)
    return (C[end] - e) / R


def signals(D, sym, side):
    W = ote.world(D, side)
    P = ote.prepare(W)
    B, A5, Z, dk = P["B5"], P["atr5"], P["Z"], P["dk"]
    h, l, last = B["h"], B["l"], B["last"]
    H1, L1, C1, mins, t = W["h"], W["l"], W["c"], W["min"], W["t"]
    out, seen = [], set()
    for j in range(LOOK + 2, len(B["c"]) - 1):
        if not (KZ0 - 5 <= mins[last[j]] < KZ1 - 1):
            continue
        A = A5[j]
        if not np.isfinite(A) or A <= 0:
            continue
        a = j - LOOK
        iX = a + int(np.argmax(h[a:j + 1]))
        if iX == j or iX <= a:
            continue
        iO = a + int(np.argmin(l[a:iX + 1]))
        X, O = h[iX], l[iO]
        s = X - O
        if iO == iX or s < 2 * A or (iO, iX) in seen:
            continue
        e = X - 0.618 * s
        if l[iX + 1:j + 1].min() <= e:
            continue
        mm = np.arange(last[j] + 1, last[j + 1] + 1)
        mm = mm[(mins[mm] >= KZ0) & (mins[mm] < KZ1)]
        nh = np.flatnonzero(H1[mm] > X)
        if len(nh):
            mm = mm[:nh[0]]
        hit = np.flatnonzero(L1[mm] < e)
        if not len(mm) or not len(hit):
            continue
        now = last[j]
        zones = ote.active(Z, now, t[now], e - 0.15 * A, e + 0.15 * A)
        if not zones:
            continue
        seen.add((iO, iX))
        f = int(mm[hit[0]])
        stop = X - 0.79 * s - 0.1 * A
        end = f
        while end < len(C1) - 1 and not (955 <= mins[end] < 1200):
            end += 1
        out.append(dict(sym=sym, side=side, t=int(t[f]), day=int(dk[f]), conf=len({z[1] for z in zones}),
                        trend4h=bool(ote.trend_up(P["T4h"], f)), r=exit_path(H1, L1, C1, f, end, e, stop, A),
                        r_2R=exit_path_fixed(H1, L1, C1, f, end, e, stop), risk_bp=(e - stop) / abs(e) * 1e4))
    return out


def exit_path_fixed(H, L, C, f, end, e, stop, T=2.0):
    """Контроль: один тейк 2R без сопровождения."""
    R = e - stop
    for k in range(f, end + 1):
        if L[k] <= stop:
            return -1.0
        if k > f and H[k] >= e + T * R:
            return T
    return (C[end] - e) / R


def trades():
    p = ROOT / "data-cache" / "m25_public.pkl"
    if p.exists():
        return pd.read_pickle(p)
    rows = []
    for sym in ("NQ", "ES"):
        D = duka.load(sym)
        for side in (1, -1):
            rows += signals(D, sym, side)
    T = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
    T.to_pickle(p)
    return T


if __name__ == "__main__":
    T = trades()
    base = T[T.trend4h]
    report("OTE 0.618 · тренд 4H · БУ 1.5R + трейл 2·ATR + тейк 4R (основная)", base)
    report("  по инструментам: NQ", base[base.sym == "NQ"])
    report("  по инструментам: ES", base[base.sym == "ES"])
    report("  ≥ 2 конфлюенса", base[base.conf >= 2])
    report("Контроль: тейк 2R без сопровождения", base.assign(r=base.r_2R))
    report("Контроль: без фильтра 4H", T)
