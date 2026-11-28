"""
qm.data — data loaders with a cache.

    yahoo_daily("SPY", adj=True)  → pandas Series of closes by date (adj=True — dividend-adjusted)
    fred("IR3TIB01USM156N")       → Series of a monthly rate in percent
    rate_on(series, "2026-11-10") → the rate known on that date (2-month publication lag)

Cache — data-cache/ in the repository root (files D_*.json, F_*.csv).
"""
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import pandas as pd

CACHE = Path(__file__).resolve().parent.parent / "data-cache"
CACHE.mkdir(exist_ok=True)
MAX_AGE = float(os.environ.get("QM_CACHE_HOURS", 24)) * 3600   # QM_CACHE_HOURS=100000 — cache only


def _fresh(path):
    return path.exists() and time.time() - path.stat().st_mtime < MAX_AGE


def _curl(url):
    """Download with the system curl (bundled with Windows 10+). FRED often stalls Python urllib requests
    but serves curl normally."""
    exe = shutil.which("curl") or r"C:\Windows\System32\curl.exe"
    res = subprocess.run([exe, "-s", "-f", "-m", "60", "-A", "Mozilla/5.0", url], capture_output=True, timeout=90)
    if res.returncode != 0:
        raise OSError(f"curl exit code {res.returncode}")
    return res.stdout.decode("utf-8")


def _node(url):
    """Download with Node.js fetch. FRED answers Node but often stalls Python urllib and curl
    (connection fingerprint filtering), so Node is tried first for FRED when it is installed."""
    exe = shutil.which("node")
    if not exe:
        raise OSError("node is not installed")
    js = ("fetch(process.argv[1],{headers:{'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'}})"
          ".then(r=>{if(!r.ok)process.exit(2);return r.text()}).then(t=>process.stdout.write(t)).catch(()=>process.exit(3))")
    res = subprocess.run([exe, "-e", js, url], capture_output=True, timeout=90)
    if res.returncode != 0:
        raise OSError(f"node exit code {res.returncode}")
    return res.stdout.decode("utf-8")


def _get(url, tries=3):
    """Fetch text from a URL: 3 attempts with a pause; raises if the network fails (the caller falls back to the old cache)."""
    if "stlouisfed.org" in url:
        for fetcher in (_node, _curl):
            try:
                return fetcher(url)
            except (OSError, subprocess.TimeoutExpired):
                pass
        raise OSError("FRED did not respond via node or curl")
    for k in range(tries):
        try:
            # full browser header: FRED stalls requests with a short User-Agent
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8")
        except OSError:
            if k == tries - 1:
                return _curl(url)                     # last attempt via curl
            time.sleep(2 * (k + 1))


def _refresh(path, fetch):
    """Refresh a cache file if it is stale. No network but an old file exists — use it (with a warning)."""
    if _fresh(path):
        return
    try:
        fetch()
    except OSError as e:
        if not path.exists():
            raise
        print(f"  (no network for {path.name}: {e.__class__.__name__} — using cache)")


def yahoo_daily(sym, adj=False):
    """Full-history daily closes from Yahoo. Dates are New York dates (+6 hour shift)."""
    name = "".join(ch for ch in sym if ch.isupper())
    path = CACHE / f"D_{name}{'_adj' if adj else ''}.json"
    def fetch():
        j = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&period1=0&period2=9999999999"))["chart"]["result"][0]
        closes = j["indicators"]["adjclose"][0]["adjclose"] if adj else j["indicators"]["quote"][0]["close"]
        rows = [[time.strftime("%Y-%m-%d", time.gmtime(t + 6 * 3600)), c] for t, c in zip(j["timestamp"], closes) if c is not None and c > 0]
        path.write_text(json.dumps(rows))
        time.sleep(0.3)
    _refresh(path, fetch)
    rows = json.loads(path.read_text())
    s = pd.Series({d: p for d, p in rows}, dtype=float)   # on a duplicate date the last value wins
    return s.sort_index()


def fred(series_id):
    """Monthly FRED series (no API key). Key — 'YYYY-MM', value — rate in percent."""
    path = CACHE / f"F_{series_id}.csv"
    _refresh(path, lambda: path.write_text(_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}")))
    out = {}
    for line in path.read_text().strip().split("\n")[1:]:
        d, v = line.split(",")[:2]
        if v and v != ".":
            out[d[:7]] = float(v)
    return out


def rate_on(monthly, date):
    """The rate actually known on `date`: the value for the month 2 months earlier
    (statistics are published with a lag). If missing, look further back, up to 24 months.
    Protects against lookahead bias."""
    y, m = int(date[:4]), int(date[5:7]) - 2
    for _ in range(24):
        if m < 1:
            m += 12
            y -= 1
        v = monthly.get(f"{y}-{m:02d}")
        if v is not None:
            return v
        m -= 1
    return None
