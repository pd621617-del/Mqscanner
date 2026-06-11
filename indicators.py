"""Shared technical indicator helpers — pure functions on float lists.

All calculations use true EMA (exponential), SMA (simple),
and high/low-based ADR where applicable.
"""
from __future__ import annotations
from models import DailyBar


# ── Moving averages ──

def sma(values: list[float], period: int) -> list[float]:
    """Simple moving average."""
    if period <= 0 or not values:
        return []
    result: list[float] = []
    cum = 0.0
    for i, v in enumerate(values):
        cum += v
        if i >= period:
            cum -= values[i - period]
            result.append(cum / period)
        else:
            result.append(cum / (i + 1))  # pre-period: expanding average
    return result


def ema(values: list[float], period: int) -> list[float]:
    """Exponential moving average (true EMA)."""
    if period <= 0 or not values:
        return []
    k = 2.0 / (period + 1)
    result: list[float] = [values[0]]
    for v in values[1:]:
        result.append(v * k + result[-1] * (1 - k))
    return result


# ── MACD ──

def macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[list[float], list[float], list[float]]:
    """MACD line, signal line, histogram.

    Returns (macd_line, signal_line, histogram).
    All three lists are the same length (= len(closes) – (slow - 1) pre-period
    needed for SMA emulation).  Uses true EMA throughout.
    """
    if len(closes) < slow + 1:
        return [], [], []
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)
    macd_line = [f - s for f, s in zip(ema_fast, ema_slow)]
    signal_line = ema(macd_line, signal)
    histogram = [m - s for m, s in zip(macd_line, signal_line)]
    return macd_line, signal_line, histogram


# ── ADR (average daily range, high-low based) ──

def adr_pct(bars: list[DailyBar], period: int = 20) -> float:
    """Average (high - low) / close * 100 over last N bars."""
    if len(bars) < period:
        return 0.0
    total = 0.0
    for b in bars[-period:]:
        total += (b.high - b.low) / b.close * 100
    return total / period


# ── Volume ──

def avg_volume(bars: list[DailyBar], period: int = 20) -> float:
    """Average volume over last N bars."""
    if len(bars) < period:
        return 0.0
    return sum(b.volume for b in bars[-period:]) / period


def relative_volume(bars: list[DailyBar], period: int = 20) -> float:
    """Latest volume / average volume over last N bars."""
    if len(bars) < 1:
        return 0.0
    avg = avg_volume(bars, period)
    return bars[-1].volume / avg if avg > 0 else 0.0


def dollar_volume(bars: list[DailyBar], period: int = 20) -> float:
    """Latest close * average volume over last N bars."""
    if len(bars) < 1:
        return 0.0
    return bars[-1].close * avg_volume(bars, period)


# ── Price extremes ──

def prior_high(bars: list[DailyBar], period: int = 20) -> float:
    """Highest high of the previous N bars, excluding the latest bar."""
    lookback = bars[-(period + 1):-1]  # exclude latest
    if not lookback:
        return 0.0
    return max(b.high for b in lookback)


def range_pct(bars: list[DailyBar], period: int = 10) -> float:
    """(Highest high - lowest low) / close * 100 over last N bars."""
    chunk = bars[-period:]
    if not chunk:
        return 0.0
    high = max(b.high for b in chunk)
    low = min(b.low for b in chunk)
    close = chunk[-1].close
    return (high - low) / close * 100 if close > 0 else 0.0


# ── Helpers ──

def pct_above(value: float, reference: float) -> float:
    """Percentage value is above reference."""
    if reference == 0:
        return 0.0
    return (value - reference) / reference * 100


def pct_below(value: float, reference: float) -> float:
    """Percentage value is below reference."""
    if reference == 0:
        return 0.0
    return (reference - value) / reference * 100