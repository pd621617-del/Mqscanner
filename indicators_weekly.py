"""
Weekly technical indicator helpers.
"""

from __future__ import annotations
from typing import List, Dict, Any
from models import DailyBar


def to_weekly_bars(daily_bars: List[DailyBar]) -> List[Dict[str, Any]]:
    """
    Convert daily bars to weekly bars (5 trading days per week).
    Returns list of dicts with keys: open, high, low, close, volume.
    """
    if not daily_bars:
        return []
    weekly = []
    i = 0
    n = len(daily_bars)
    while i < n:
        # take up to 5 days
        chunk = daily_bars[i:i+5]
        if not chunk:
            break
        weekly_open = chunk[0].open
        weekly_high = max(b.high for b in chunk)
        weekly_low = min(b.low for b in chunk)
        weekly_close = chunk[-1].close
        weekly_volume = sum(b.volume for b in chunk)
        weekly.append({
            'open': weekly_open,
            'high': weekly_high,
            'low': weekly_low,
            'close': weekly_close,
            'volume': weekly_volume,
        })
        i += 5
    return weekly


def sma(values: List[float], period: int) -> List[float]:
    """Simple moving average."""
    if period <= 0 or not values:
        return []
    result: List[float] = []
    cum = 0.0
    for i, v in enumerate(values):
        cum += v
        if i >= period:
            cum -= values[i - period]
            result.append(cum / period)
        else:
            result.append(cum / (i + 1))
    return result


def weekly_trend_check(daily_bars: List[DailyBar]) -> Dict[str, Any]:
    """
    Check weekly trend template: price > wSMA10 > wSMA30 > wSMA40, with wSMA40 rising.
    Returns dict with keys:
        weekly_trend_pass: bool
        w_sma10: float (latest wSMA10)
        w_sma40: float (latest wSMA40)
        w_trend_note: str (explanation)
    """
    weekly = to_weekly_bars(daily_bars)
    if len(weekly) < 40:  # need at least 40 weeks for wSMA40
        return {
            "weekly_trend_pass": False,
            "w_sma10": 0.0,
            "w_sma40": 0.0,
            "w_trend_note": "Insufficient weekly data (<40 weeks)",
        }

    weekly_closes = [w['close'] for w in weekly]
    w_sma10 = sma(weekly_closes, 10)[-1]
    w_sma30 = sma(weekly_closes, 30)[-1]
    w_sma40 = sma(weekly_closes, 40)[-1]

    # wSMA40 rising: compare current vs 2 weeks ago (10 trading days)
    if len(weekly_closes) >= 42:
        w_sma40_2ago = sma(weekly_closes[:-10], 40)[-1]  # approx 2 weeks prior
    else:
        w_sma40_2ago = w_sma40
    w_sma40_rising = w_sma40 > w_sma40_2ago

    price = weekly_closes[-1]
    weekly_trend_pass = (price > w_sma10 > w_sma30 > w_sma40) and w_sma40_rising

    note_parts = []
    if price > w_sma10:
        note_parts.append("price>wSMA10")
    else:
        note_parts.append("price<=wSMA10")
    if w_sma10 > w_sma30:
        note_parts.append("wSMA10>wSMA30")
    else:
        note_parts.append("wSMA10<=wSMA30")
    if w_sma30 > w_sma40:
        note_parts.append("wSMA30>wSMA40")
    else:
        note_parts.append("wSMA30<=wSMA40")
    if w_sma40_rising:
        note_parts.append("wSMA40 rising")
    else:
        note_parts.append("wSMA40 flat/falling")

    w_trend_note = " ".join(note_parts)

    return {
        "weekly_trend_pass": weekly_trend_pass,
        "w_sma10": w_sma10,
        "w_sma40": w_sma40,
        "w_trend_note": w_trend_note,
    }