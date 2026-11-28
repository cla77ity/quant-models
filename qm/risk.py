"""
qm.risk — return and risk metrics.

Every function takes DAILY strategy returns: an array like 0.012 (= +1.2% for the day), -0.004 (= -0.4%).
Annual figures are obtained by scaling (× 252 trading days).

Notation:
    r      — array of daily returns (numpy array or pandas Series)
    np.mean(r)        — mean
    np.std(r, ddof=1) — sample standard deviation (divide by n-1)
    252    — trading days per year
"""
import numpy as np

DAYS = 252  # trading days per year


# ------------------------------------------------------------------ returns

def equity_curve(r):
    """Equity curve: growth of $1.
    Returns compound: +10% then -10% = 1.1 × 0.9 = 0.99 (−1%)."""
    return np.cumprod(1 + np.asarray(r))


def cagr(r):
    """Compound annual growth rate (CAGR): total growth ** (1 / years) - 1.
    Example: capital doubles in 10 years → 2 ** (1/10) - 1 = 7.2% a year."""
    r = np.asarray(r)
    years = len(r) / DAYS
    return equity_curve(r)[-1] ** (1 / years) - 1


# ------------------------------------------------------------------ risk

def volatility(r):
    """Annualised volatility = std of daily returns × √252
    (variances of independent days add up, volatility is the square root of variance)."""
    return np.std(r, ddof=1) * np.sqrt(DAYS)


def sharpe(r):
    """Sharpe ratio = mean return / volatility, annualised.
    mean × 252 / (std × √252) = mean / std × √252.
    Returns are already in excess of the risk-free rate (CFD / futures funding is deducted), so no rate is subtracted."""
    r = np.asarray(r)
    sd = np.std(r, ddof=1)
    return np.mean(r) / sd * np.sqrt(DAYS) if sd > 0 else 0.0


def sortino(r):
    """Like Sharpe, but only DOWNSIDE moves count as risk.
    Denominator — downside deviation: root mean square of negative returns."""
    r = np.asarray(r)
    downside = np.sqrt(np.mean(np.minimum(r, 0) ** 2))
    return np.mean(r) / downside * np.sqrt(DAYS) if downside > 0 else 0.0


def drawdown_series(r):
    """Daily drawdown: how far equity is below its running peak (0 … -1).
    np.maximum.accumulate — running maximum: [1, 3, 2, 5] → [1, 3, 3, 5]."""
    eq = equity_curve(r)
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]   # starting capital (1.0) also counts as a peak
    return eq / peak - 1


def max_drawdown(r):
    """Maximum drawdown — the deepest fall from a peak (e.g. -0.28 = -28%)."""
    return drawdown_series(r).min()


def calmar(r):
    """Calmar = CAGR / |max drawdown|."""
    dd = max_drawdown(r)
    return cagr(r) / -dd if dd < 0 else np.nan


def t_stat(r):
    """t-statistic of the mean = mean / (std / √n). |t| > 2 ≈ significant at 95%.
    Relation to Sharpe: t ≈ Sharpe × √years, so a Sharpe of 0.5 needs about 16 years of data to be significant."""
    r = np.asarray(r)
    sd = np.std(r, ddof=1)
    return np.mean(r) / (sd / np.sqrt(len(r))) if sd > 0 else 0.0


# ------------------------------------------------------------------ tail risk

def var_historical(r, level=0.99):
    """Historical VaR: "on 99% of days we lose no more than X" — the 1% quantile of daily returns,
    returned as a positive loss. Says nothing about how bad the remaining 1% is."""
    return -np.quantile(np.asarray(r), 1 - level)


def cvar_historical(r, level=0.99):
    """CVaR / Expected Shortfall: the mean loss on the worst 1% of days.
    Captures fat tails, which is why bank regulation (Basel) moved from VaR to it."""
    r = np.asarray(r)
    cut = np.quantile(r, 1 - level)
    return -r[r <= cut].mean()


def var_parametric(r, level=0.99):
    """Parametric (Gaussian) VaR: mean - z × std (z = 2.33 for 99%).
    If the historical VaR is larger, the market has fat tails."""
    z = {0.95: 1.645, 0.99: 2.326}[level]
    r = np.asarray(r)
    return -(np.mean(r) - z * np.std(r, ddof=1))


# ------------------------------------------------------------------ Monte Carlo

def bootstrap_drawdowns(r, runs=2000, block=20, seed=1):
    """Block-bootstrap Monte Carlo: reshuffle history in blocks of `block` days and record the drawdowns
    that a different ordering of the same days would produce. Blocks keep losing streaks together.
    Returns an array of maximum drawdowns per run."""
    r = np.asarray(r)
    rng = np.random.default_rng(seed)
    n, out = len(r), []
    for _ in range(runs):
        starts = rng.integers(0, n - block, size=n // block + 1)
        path = np.concatenate([r[s:s + block] for s in starts])[:n]
        out.append(max_drawdown(path))
    return np.array(out)


# ------------------------------------------------------------------ summary

def summary(r):
    """All headline figures as a dict."""
    return {
        "cagr": cagr(r), "vol": volatility(r), "sharpe": sharpe(r), "sortino": sortino(r),
        "max_dd": max_drawdown(r), "calmar": calmar(r), "t": t_stat(r),
        "var99": var_historical(r), "cvar99": cvar_historical(r),
    }


def fmt(s):
    """One-line summary for printing."""
    return (f"Sharpe {s['sharpe']:.2f}  {s['cagr']:+.1%}/yr  vol {s['vol']:.1%}  max DD {s['max_dd']:.1%}  "
            f"VaR99 {s['var99']:.2%}/day  CVaR99 {s['cvar99']:.2%}/day")
