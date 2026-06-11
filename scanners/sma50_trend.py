"""SMA50 Trend scanner — cache-only, no yfinance.

Finds stocks in a strong uptrend defined by price > SMA50 > SMA200
with rising SMA50. Optional pullback to SMA50 zone.

Uses true SMA calculations and volume/ADR filters.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from models import DailyBars
from indicators import (
    sma, adr_pct, avg_volume, relative_volume, dollar_volume, pct_above,
)

logger = logging.getLogger(__name__)


@dataclass
class SMA50TrendConfig:
    min_price: float = 3.0
    min_dollar_vol: float = 5_000_000
    min_bars: int = 200
    min_adr_pct: float = 3.5
    sma50_trend_period: int = 50
    sma200_trend_period: int = 200
    sma50_rising_days: int = 10  # days to check for SMA50 rising
    max_sma50_extension_pct: float = 15.0  # max % above SMA50 to avoid extended
    pullback_zone_lower: float = -5.0  # max % below SMA50 for pullback
    pullback_zone_upper: float = 5.0   # max % above SMA50 for pullback


@dataclass
class SMA50TrendResult:
    ticker: str
    price: float
    pct_change: float
    sma50: float
    sma200: float
    adr_pct: float
    rel_vol: float
    dollar_vol: float
    dist_sma50_pct: float
    sma50_rising: bool
    in_pullback_zone: bool
    trend_pass: bool  # price > sma50 > sma200 and sma50 rising
    score: int
    notes: str = ""


def _signed_pct(value: float, reference: float) -> float:
    if reference == 0:
        return 0.0
    return (value - reference) / reference * 100


def scan_sma50_trend(
    universe: dict[str, DailyBars],
    cfg: SMA50TrendConfig | None = None,
) -> list[SMA50TrendResult]:
    """Run SMA50 Trend scanner over pre-filtered universe.

    Returns results sorted by score descending.
    """
    if cfg is None:
        cfg = SMA50TrendConfig()

    results: list[SMA50TrendResult] = []

    for sym, data in universe.items():
        bars = data.bars
        closes = [b.close for b in bars]
        vols = [b.volume for b in bars]
        n = len(closes)
        if n < cfg.sma200_trend_period + 20:
            continue

        price = closes[-1]
        pct_chg = (price - closes[-2]) / closes[-2] * 100 if n >= 2 else 0.0

        # SMAs
        sma50_vals = sma(closes, cfg.sma50_trend_period)
        sma200_vals = sma(closes, cfg.sma200_trend_period)
        if len(sma50_vals) < cfg.sma50_rising_days or len(sma200_vals) < 1:
            continue
        sma50 = sma50_vals[-1]
        sma200 = sma200_vals[-1]
        sma50_prev = sma50_vals[-cfg.sma50_rising_days] if len(sma50_vals) >= cfg.sma50_rising_days else sma50

        # ADR and volume filters
        adr = adr_pct(bars)
        rel_vol = relative_volume(bars)
        dv = dollar_volume(bars)

        # Conditions
        price_above_sma50 = price > sma50
        sma50_above_sma200 = sma50 > sma200
        sma50_rising = sma50 > sma50_prev
        dist_sma50 = _signed_pct(price, sma50)
        not_too_extended = dist_sma50 <= cfg.max_sma50_extension_pct
        in_pullback_zone = cfg.pullback_zone_lower <= dist_sma50 <= cfg.pullback_zone_upper

        # Trend pass: core uptrend conditions
        trend_pass = price_above_sma50 and sma50_above_sma200 and sma50_rising

        # Score calculation
        score = 0
        if price_above_sma50: score += 20
        if sma50_above_sma200: score += 20
        if sma50_rising: score += 20
        if adr >= cfg.min_adr_pct: score += 10
        if not_too_extended: score += 10
        if in_pullback_zone: score += 10  # bonus for being in pullback zone
        score = max(0, min(100, score))

        # Only return rows with confirmed trend
        if not trend_pass:
            continue

        notes_parts = []
        if sma50_rising: notes_parts.append("SMA50↑")
        if in_pullback_zone: notes_parts.append("pullback zone")
        if not_too_extended: notes_parts.append("not extended")
        notes = " ".join(notes_parts)

        results.append(SMA50TrendResult(
            ticker=sym,
            price=price,
            pct_change=pct_chg,
            sma50=sma50,
            sma200=sma200,
            adr_pct=adr,
            rel_vol=rel_vol,
            dollar_vol=dv,
            dist_sma50_pct=dist_sma50,
            sma50_rising=sma50_rising,
            in_pullback_zone=in_pullback_zone,
            trend_pass=trend_pass,
            score=score,
            notes=notes,
        ))

    # Sort by score descending
    results.sort(key=lambda r: (-r.score, r.ticker))
    return results


def format_txt(results: list[SMA50TrendResult], limit: int = 80) -> str:
    lines = []
    lines.append("SMA50 TREND FOLLOWING")
    lines.append("=" * 80)
    lines.append(f"{len(results)} candidates")
    lines.append(f"{'#':<4} {'Price':>6} {'Chg%':>5} {'SMA50':>7} {'SMA200':>7} {'ADR%':>5} {'RVol':>5} {'Dist%':>6} {'Score':>3} Notes")
    lines.append("-" * 80)
    for i, r in enumerate(results[:limit], 1):
        ticker = f"{r.ticker}"
        lines.append(
            f"{i:>3} {ticker:<6} {r.price:>6.2f} {r.pct_change:>5.2f} "
            f"{r.sma50:>7.2f} {r.sma200:>7.2f} {r.adr_pct:>5.1f} {r.rel_vol:>5.2f} "
            f"{r.dist_sma50_pct:>6.2f} {r.score:>3} {r.notes}"
        )
    return chr(10).join(lines)


def format_csv(results: list[SMA50TrendResult]) -> str:
    lines = [
        "ticker,price,pct_change,sma50,sma200,adr_pct,rel_vol,dollar_vol,dist_sma50_pct,sma50_rising,in_pullback_zone,trend_pass,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.pct_change:.2f},{r.sma50:.2f},{r.sma200:.2f},"
            f"{r.adr_pct:.2f},{r.rel_vol:.2f},{r.dollar_vol:.0f},{r.dist_sma50_pct:.2f},"
            f"{int(r.sma50_rising)},{int(r.in_pullback_zone)},{int(r.trend_pass)},{r.score},\"{r.notes}\""
        )
    return "\n".join(lines)