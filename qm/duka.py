"""
qm.duka — минутки индексов США с Dukascopy (USATECH = NAS100 ≈ NQ, USA500 = US500 ≈ ES) и настоящих фьючерсов
NQ=F / ES=F с Yahoo (только последние ~30 дней — для сверки).

Dukascopy отдаёт по одному файлу на день: BID_candles_min_1.bi5 (LZMA), записи по 24 байта, big-endian:
    секунды от начала дня UTC (int32), open, close, low, high (int32, цена × 1000), объём (float32).
Месяц в URL — с нуля (январь = 00). Кэш: data-cache/DK_<sym>_1m.npz, дозагружаются только новые дни.
Это CFD на кэш-индекс: внутри дня ходит как фьючерс (без базиса), объём условный.

Возвращает тот же dict, что qm.scalp.load: sym, t (мс), o, h, l, c, v, date, min (NY), atr.
"""
import datetime as dt
import json
import lzma
import struct
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .intraday import ny
from .ict import atr14

try:
    from .data import CACHE
except ImportError:                                                   # pragma: no cover
    from pathlib import Path
    CACHE = Path(__file__).resolve().parents[1] / "data-cache"

DK = {"NQ": "USATECHIDXUSD", "ES": "USA500IDXUSD"}
URL = "http://datafeed.dukascopy.com/datafeed/{inst}/{y}/{m:02d}/{d:02d}/BID_candles_min_1.bi5"


def _day(inst, day):
    u = URL.format(inst=inst, y=day.year, m=day.month - 1, d=day.day)
    for k in range(4):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            break
        except OSError:
            time.sleep(1 + 2 * k)
    else:
        return None
    if not raw:
        return np.zeros((0, 6))
    b = lzma.decompress(raw)
    base = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp()) * 1000
    rows = [struct.unpack(">5if", b[i:i + 24]) for i in range(0, len(b) - 23, 24)]
    a = np.array([[base + r[0] * 1000, r[1] / 1000, r[4] / 1000, r[3] / 1000, r[2] / 1000, r[5]] for r in rows])  # t o h l c v
    live = ~((a[:, 5] == 0) & (a[:, 2] == a[:, 3]))                    # плоские минутки без сделок (рынок закрыт) — мимо
    return a[live]


def dukascopy(sym, start="2023-01-01", end=None):
    """Минутки NQ/ES-прокси с Dukascopy: t o h l c v (массив N×6), кэш с дозагрузкой."""
    inst = DK[sym]
    path = CACHE / f"DK_{sym}_1m.npz"
    have = np.load(path)["a"] if path.exists() else np.zeros((0, 6))
    d0 = dt.date.fromisoformat(start)
    d1 = dt.date.fromisoformat(end) if end else dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    if len(have):
        last = dt.datetime.fromtimestamp(have[-1, 0] / 1000, dt.timezone.utc).date()
        first = dt.datetime.fromtimestamp(have[0, 0] / 1000, dt.timezone.utc).date()
        days = [d for d in (d0 + dt.timedelta(n) for n in range((d1 - d0).days + 1)) if d < first or d > last]
    else:
        days = [d0 + dt.timedelta(n) for n in range((d1 - d0).days + 1)]
    days = [d for d in days if d.weekday() != 5]                       # суббота — рынок закрыт
    if days:
        print(f"  Dukascopy {sym}: качаю {len(days)} дней…", flush=True)
        with ThreadPoolExecutor(8) as ex:
            parts = list(ex.map(lambda d: _day(inst, d), days))
        new = [p for p in parts if p is not None and len(p)]
        if new:
            a = np.concatenate([have] + new)
            a = a[np.argsort(a[:, 0], kind="stable")]
            a = a[np.concatenate([[True], np.diff(a[:, 0]) > 0])]
            np.savez_compressed(path, a=a)
            have = a
    return have


def yahoo_1m(sym):
    """Настоящие фьючерсы NQ=F / ES=F, минутки за последние ~29 дней (лимит Yahoo: окно ≤ 8 дней)."""
    path = CACHE / f"Y_{sym}F_1m.json"
    old = {r[0]: r for r in json.loads(path.read_text())} if path.exists() else {}
    now = int(time.time())
    for k in range(4):
        p2 = now - k * 7 * 86400
        p1 = p2 - 7 * 86400
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}=F?interval=1m&period1={p1}&period2={p2}"
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            r = j["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            for i, t in enumerate(r.get("timestamp") or []):
                row = [t * 1000, q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i] or 0]
                if None not in row[1:5]:
                    old[row[0]] = row
        except (OSError, KeyError, TypeError, ValueError):
            pass
        time.sleep(0.4)
    rows = [old[t] for t in sorted(old)]
    path.write_text(json.dumps(rows))
    return np.array(rows, float) if rows else np.zeros((0, 6))


def as_D(sym, a):
    """Массив N×6 → dict как у qm.scalp.load."""
    d, m, _ = ny(a[:, 0].astype(np.int64))
    atr = np.array([np.nan if x is None else x for x in atr14(a[:, 2], a[:, 3], a[:, 4])])
    return dict(sym=sym, t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5], date=d, min=m, atr=atr)


def load(sym, start="2023-01-01", source="duka"):
    """sym = 'NQ' или 'ES'. source='duka' — Dukascopy CFD (годы истории), 'yahoo' — фьючерс за ~30 дней."""
    return as_D(sym, dukascopy(sym, start) if source == "duka" else yahoo_1m(sym))
