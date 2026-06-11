"""SPY-based market regime detection — cache-only.

Five-level classification using SMA50/150/200 alignment (Minervini trend template
applied to the index). Fail-open: returns UNKNOWN with gate_level=0 if SPY is not
in the cache, so scanners still run.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models import DailyBars

logger = logging.getLogger(__name__)

_SPY_TICKER = "SPY"


@dataclass
class RegimeResult:
    regime: str            # BULL_STRONG | BULL | CAUTION | BEAR | UNKNOWN
    spy_price: float
    spy_sma50: float
    spy_sma150: float
    spy_sma200: float
    spy_pct_vs_50ma: float  # signed: positive = above 50MA
    spy_5d_perf: float
    spy_20d_perf: float
    gate_level: int         # 0=full, 1=warn, 2=warn+highlight, 3=bear-warn
    display_line: str


def _bar_chart(pct: float, scale: float = 10.0) -> str:
    """Filled/unfilled ASCII bar: ±pct mapped to 20 chars."""
    filled = min(20, max(0, round((pct + scale) / (2 * scale) * 20)))
    return "█" * filled + "░" * (20 - filled)


def detect_regime(cache: "dict[str, DailyBars] | None" = None) -> RegimeResult:
    """Detect current market regime from SPY bars.

    Args:
        cache: Pre-loaded bar cache (e.g. from load_all_bars()). If None, loads
               SPY from the database directly.
    """
    from indicators import sma

    spy_data = None

    if cache is not None:
        spy_data = cache.get(_SPY_TICKER) or cache.get(_SPY_TICKER.lower())
    else:
        try:
            from cache_reader import load_all_bars
            cache_partial = load_all_bars(min_bars=200, max_days_stale=5)
            spy_data = cache_partial.get(_SPY_TICKER)
        except Exception as e:
            logger.warning("market_regime: failed loading cache for SPY: %s", e)

    if spy_data is None or len(spy_data.bars) < 210:
        logger.warning("market_regime: SPY not in cache or too few bars — returning UNKNOWN")
        return RegimeResult(
            regime="UNKNOWN",
            spy_price=0.0,
            spy_sma50=0.0, spy_sma150=0.0, spy_sma200=0.0,
            spy_pct_vs_50ma=0.0,
            spy_5d_perf=0.0, spy_20d_perf=0.0,
            gate_level=0,
            display_line="MARKET REGIME: UNKNOWN (SPY not in cache — all scans proceed)",
        )

    bars = spy_data.bars
    closes = [b.close for b in bars]
    n = len(closes)
    price = closes[-1]

    sma50_arr = sma(closes, 50)
    sma150_arr = sma(closes, 150)
    sma200_arr = sma(closes, 200)

    s50 = sma50_arr[-1]
    s150 = sma150_arr[-1]
    s200 = sma200_arr[-1]

    sma200_prev = sma200_arr[-20] if n >= 220 else sma200_arr[0]
    sma200_rising = s200 > sma200_prev

    pct_vs_50ma = (price - s50) / s50 * 100 if s50 > 0 else 0.0
    perf_5d = (closes[-1] - closes[-6]) / closes[-6] * 100 if n >= 6 else 0.0
    perf_20d = (closes[-1] - closes[-21]) / closes[-21] * 100 if n >= 21 else 0.0

    # ── Classification ─────────────────────────────────────────────────────────
    # Minervini trend template applied to the index.
    if price > s50 > s150 > s200 and sma200_rising:
        regime = "BULL_STRONG"
        gate_level = 0
        icon = "✅"
    elif price > s50 and price > s200:
        regime = "BULL"
        gate_level = 0
        icon = "🟢"
    elif price < s50 and price > s200:
        regime = "CAUTION"
        gate_level = 1
        icon = "⚠️ "
    else:
        regime = "BEAR"
        gate_level = 2
        icon = "⛔"

    bar = _bar_chart(pct_vs_50ma, scale=8.0)
    sign = "+" if pct_vs_50ma >= 0 else ""
    display_line = (
        f"{icon} MARKET REGIME: {regime:<12}  [{bar}]  "
        f"SPY {sign}{pct_vs_50ma:.1f}% vs 50MA | "
        f"5d {'+' if perf_5d >= 0 else ''}{perf_5d:.1f}% | "
        f"20d {'+' if perf_20d >= 0 else ''}{perf_20d:.1f}%"
    )

    return RegimeResult(
        regime=regime,
        spy_price=price,
        spy_sma50=s50,
        spy_sma150=s150,
        spy_sma200=s200,
        spy_pct_vs_50ma=pct_vs_50ma,
        spy_5d_perf=perf_5d,
        spy_20d_perf=perf_20d,
        gate_level=gate_level,
        display_line=display_line,
    )
