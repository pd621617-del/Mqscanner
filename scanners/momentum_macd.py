"""Momentum + MACD Context Scanner — cache-only, no yfinance.

Finds stocks with momentum-breakout context where MACD confirms
price/volume action.  Reads DailyBars from cache_reader, applies
strict common-stock filters via universe_filter, computes indicators
from indicators.py, then ranks and badges results.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from models import DailyBars
from indicators import (
    ema, sma, macd, adr_pct, avg_volume, relative_volume,
    dollar_volume, prior_high, range_pct, pct_above,
)
logger = logging.getLogger(__name__)


# ── Config ──

@dataclass
class MomentumMacdConfig:
    min_price: float = 10.0
    min_dollar_vol: float = 50_000_000
    min_bars: int = 200
    chase_risk_ema10_pct: float = 8.0
    pullback_max_range_pct: float = 6.0
    breakout_min_rel_vol: float = 1.5
    pullback_max_rel_vol: float = 1.0
    ep_gap_threshold: float = 5.0  # not used here, but kept for consistency


@dataclass
class MomentumMacdResult:
    ticker: str
    close: float
    pct_change: float
    rel_vol: float
    macd_line: float
    signal_line: float
    histogram: float
    hist_rising: bool
    constructive_trend: bool
    breakout_candidate: bool
    pullback_candidate: bool
    chase_risk: bool
    weak_breakout_warn: bool
    score: int
    badge: str
    notes: str = ""


# ── Core scan ──

def scan(
    universe: dict[str, DailyBars],
    cfg: MomentumMacdConfig | None = None,
) -> tuple[list[MomentumMacdResult], list[MomentumMacdResult]]:
    """Run Momentum MACD scanner over pre-filtered universe.

    Returns:
        (signal_results, monitor_results)
        signal_results: rows with badge in (Breakout, Pullback, Extended, Weak MACD)
        monitor_results: rows with badge Monitor
    """
    if cfg is None:
        cfg = MomentumMacdConfig()

    signal_results: list[MomentumMacdResult] = []
    monitor_results: list[MomentumMacdResult] = []

    for sym, data in universe.items():
        bars = data.bars
        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        lows = [b.low for b in bars]
        vols = [b.volume for b in bars]
        n = len(closes)

        price = closes[-1]

        # ── Indicators ──
        ema10_vals = ema(closes, 10)
        ema20_vals = ema(closes, 20)
        sma50_vals = sma(closes, 50)
        sma200_vals = sma(closes, 200)
        macd_line, signal_line, hist = macd(closes)

        # MACD arrays may be shorter than closes (pre-period)
        if len(hist) < 4:
            continue
        hist_val = hist[-1]
        hist_prev = hist[-2]
        macd_val = macd_line[-1]
        signal_val = signal_line[-1]

        ema10 = ema10_vals[-1]
        ema20 = ema20_vals[-1]
        sma50 = sma50_vals[-1]
        sma200 = sma200_vals[-1]

        rel_vol = relative_volume(bars)
        prior_20h = prior_high(bars, 20)
        range10 = range_pct(bars, 10)
        pct_chg = (price - closes[-2]) / closes[-2] * 100 if n >= 2 else 0.0

        # ── Conditions ──
        constructive_trend = price > ema20 > sma50 > sma200
        macd_bullish = macd_val > signal_val > 0 and hist_val > 0
        hist_rising = hist_val > hist_prev
        breakout = price > prior_20h and rel_vol >= cfg.breakout_min_rel_vol
        pullback = (
            constructive_trend
            and price > ema20
            and price <= ema10
            and range10 <= cfg.pullback_max_range_pct
            and rel_vol < cfg.pullback_max_rel_vol
            and hist_rising
        )
        extended = (
            price > ema10
            and pct_above(price, ema10) >= cfg.chase_risk_ema10_pct
            and not hist_rising
        )
        weak_breakout = price > prior_20h and not macd_bullish

        # ── Categories ──
        breakout_candidate = breakout and constructive_trend and macd_bullish and hist_rising
        pullback_candidate = pullback
        chase_risk = extended
        weak_breakout_warn = weak_breakout

        # ── Score ──
        score = 0
        if constructive_trend: score += 30
        if price > prior_20h: score += 25
        if rel_vol >= cfg.breakout_min_rel_vol: score += 20
        if macd_bullish: score += 15
        if hist_rising: score += 10
        if chase_risk: score -= 20
        if weak_breakout_warn: score -= 15
        score = max(0, min(100, score))

        # ── Badge ──
        if breakout_candidate: badge = "Breakout"
        elif pullback_candidate: badge = "Pullback"
        elif chase_risk: badge = "Extended"
        elif weak_breakout_warn: badge = "Weak MACD"
        else: badge = "Monitor"

        # ── Notes ──
        notes_parts = []
        if macd_bullish: notes_parts.append("MACD_bull")
        if hist_rising: notes_parts.append("hist_rise")
        if breakout: notes_parts.append("breakout")
        if pullback: notes_parts.append("pullback")
        notes = " ".join(notes_parts)

        r = MomentumMacdResult(
            ticker=sym, close=price, pct_change=pct_chg, rel_vol=rel_vol,
            macd_line=macd_val, signal_line=signal_val, histogram=hist_val,
            hist_rising=hist_rising, constructive_trend=constructive_trend,
            breakout_candidate=breakout_candidate, pullback_candidate=pullback_candidate,
            chase_risk=chase_risk, weak_breakout_warn=weak_breakout_warn,
            score=score, badge=badge, notes=notes,
        )

        if badge != "Monitor":
            signal_results.append(r)
        else:
            monitor_results.append(r)

    # ── Sort signals ──
    signal_results.sort(key=lambda r: (
        0 if r.breakout_candidate else 1,
        -r.score, -r.rel_vol, 0 if r.hist_rising else 1,
    ))
    monitor_results.sort(key=lambda r: -r.score)

    return signal_results, monitor_results


# ── Formatting ──

def format_txt(signal_results: list[MomentumMacdResult], limit: int = 80) -> str:
    """Fixed-width table for .txt output (signals only)."""
    lines = []
    lines.append("MOMENTUM + MACD CONTEXT SCANNER — SIGNALS")
    lines.append("=" * 110)
    lines.append(f"Total signals: {len(signal_results)}  |  Showing top {limit}")
    lines.append(f"{'#':>4} {'Ticker':<8} {'Close':>8} {'Chg%':>6} {'RVol':>5} {'MACD':>8} {'Signal':>8} {'Hist':>8} {'H+R':>4} {'Trend':>5} {'Score':>5} {'Badge':<12} Notes")
    lines.append("-" * 110)
    for i, r in enumerate(signal_results[:limit], 1):
        lines.append(
            f"{i:>4} {r.ticker:<8} {r.close:>8.2f} {r.pct_change:>6.2f} "
            f"{r.rel_vol:>5.2f} {r.macd_line:>8.4f} {r.signal_line:>8.4f} "
            f"{r.histogram:>8.4f} {'Y' if r.hist_rising else 'N':>4} "
            f"{'Y' if r.constructive_trend else 'N':>5} {r.score:>5} "
            f"{r.badge:<12} {r.notes}"
        )
    lines.append("")
    from collections import Counter
    badges = Counter(r.badge for r in signal_results)
    for badge, count in badges.most_common():
        lines.append(f"{badge}: {count}")
    return "\n".join(lines)


def format_monitor_txt(monitor_results: list[MomentumMacdResult], limit: int = 50) -> str:
    """Fixed-width table for optional monitor output."""
    lines = []
    lines.append("MOMENTUM + MACD — MONITOR (not breakout/pullback/extended/weak)")
    lines.append("=" * 100)
    lines.append(f"Total monitor: {len(monitor_results)}  |  Showing top {limit}")
    lines.append(f"{'#':>4} {'Ticker':<8} {'Close':>8} {'RVol':>5} {'Score':>5} {'Badge':<12} Notes")
    lines.append("-" * 60)
    for i, r in enumerate(monitor_results[:limit], 1):
        lines.append(f"{i:>4} {r.ticker:<8} {r.close:>8.2f} {r.rel_vol:>5.2f} {r.score:>5} {r.badge:<12} {r.notes}")
    return "\n".join(lines)


def format_monitor_txt(results: list[MomentumMacdResult], limit: int = 80) -> str:
    """Fixed-width table for monitor (non-signal) rows."""
    lines = []
    lines.append("MOMENTUM + MACD — MONITOR (no signal)")
    lines.append("=" * 110)
    lines.append(f"Total monitor: {len(results)}  |  Showing top {limit}")
    lines.append(f"{'#':>4} {'Ticker':<8} {'Close':>8} {'RVol':>5} {'Score':>5} {'Badge':<12} Notes")
    lines.append("-" * 110)
    for i, r in enumerate(results[:limit], 1):
        lines.append(
            f"{i:>4} {r.ticker:<8} {r.close:>8.2f} "
            f"{r.rel_vol:>5.2f} {r.score:>5} "
            f"{r.badge:<12} {r.notes}"
        )
    lines.append("")
    from collections import Counter
    badges = Counter(r.badge for r in results)
    for badge, count in badges.most_common():
        lines.append(f"{badge}: {count}")
    return "\n".join(lines)


def format_csv(results: list[MomentumMacdResult]) -> str:
    """CSV for .csv output."""
    lines = [
        "ticker,close,pct_change,rel_vol,macd_line,signal_line,histogram,"
        "hist_rising,constructive_trend,breakout_candidate,pullback_candidate,"
        "chase_risk,weak_breakout_warn,score,badge,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.close:.2f},{r.pct_change:.2f},{r.rel_vol:.2f},"
            f"{r.macd_line:.6f},{r.signal_line:.6f},{r.histogram:.6f},"
            f"{int(r.hist_rising)},{int(r.constructive_trend)},{int(r.breakout_candidate)},"
            f"{int(r.pullback_candidate)},{int(r.chase_risk)},{int(r.weak_breakout_warn)},"
            f"{r.score},{r.badge},{r.notes}"
        )
    return "\n".join(lines)