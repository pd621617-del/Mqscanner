"""Surf EMA9/21 + SMA50 Trend scanner — cache-only, no yfinance.

Finds strong-trend stocks pulling back toward EMA9/EMA21 zone.
Also produces SMA50 trend-following candidates as a separate list.
Uses true EMA9/EMA21 and high-low ADR.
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


@dataclass
class SurfConfig:
    min_price: float = 5.0
    min_dollar_vol: float = 50_000_000
    min_bars: int = 200
    min_adr_pct: float = 3.5
    surf_ema_fast: int = 9
    surf_ema_slow: int = 21
    sma50_trend_period: int = 50
    sma200_trend_period: int = 200
    surf_history_lookback: int = 20
    surf_min_ema_stack_ratio: float = 0.75
    surf_min_price_above_ema21_ratio: float = 0.70
    surf_max_ema21_break_pct: float = 3.0


@dataclass
class SurfResult:
    ticker: str
    price: float
    pct_change: float
    ema9: float
    ema21: float
    sma50: float
    sma200: float
    adr_pct: float
    rel_vol: float
    dollar_vol: float
    dist_to_ema9_pct: float
    dist_to_ema21_pct: float
    macd_hist: float
    macd_confirm: bool
    ema9_above_ema21: bool
    emas_rising: bool
    price_above_ema21: bool
    surf_pass: bool  # true EMA9/21 surf candidate
    score: int
    entry_price: float = 0.0
    notes: str = ""


@dataclass
class ConfluenceResult:
    ticker: str
    price: float
    pct_change: float
    setup_label: str
    ema10: float
    ema20: float
    ema21: float
    sma50: float
    sma200: float
    dist_ema10_pct: float
    dist_ema20_pct: float
    dist_ema21_pct: float
    dist_sma50_pct: float
    confluence_width_pct: float
    range_10_pct: float
    range_20_pct: float
    rel_vol: float
    dollar_vol: float
    adr_pct: float
    macd_hist: float
    macd_hist_rising: bool
    macd_bullish: bool
    score: int
    notes: str = ""


def _signed_pct(value: float, reference: float) -> float:
    if reference == 0:
        return 0.0
    return (value - reference) / reference * 100


def _ratio_true(values: list[bool]) -> float:
    return sum(1 for v in values if v) / len(values) if values else 0.0


def scan_surf(
    universe: dict[str, DailyBars],
    cfg: SurfConfig | None = None,
) -> list[SurfResult]:
    """Run Surf EMA9/21 scanner over pre-filtered universe.

    Returns results sorted by surf_pass first, then score descending.
    """
    if cfg is None:
        cfg = SurfConfig()

    results: list[SurfResult] = []

    for sym, data in universe.items():
        bars = data.bars
        closes = [b.close for b in bars]
        vols = [b.volume for b in bars]
        n = len(closes)
        if n < cfg.sma200_trend_period + 20:
            continue

        price = closes[-1]
        if price < cfg.min_price:
            continue
        
        dv = dollar_volume(bars)
        if dv < cfg.min_dollar_vol:
            continue

        pct_chg = (price - closes[-2]) / closes[-2] * 100 if n >= 2 else 0.0

        # EMAs
        ema9_vals = ema(closes, cfg.surf_ema_fast)
        ema21_vals = ema(closes, cfg.surf_ema_slow)
        ema9 = ema9_vals[-1]
        ema21 = ema21_vals[-1]
        ema9_prev = ema9_vals[-5] if len(ema9_vals) >= 5 else ema9
        ema21_prev = ema21_vals[-5] if len(ema21_vals) >= 5 else ema21
        surf_lookback = max(15, min(25, cfg.surf_history_lookback))
        surf_start = -surf_lookback
        ema_stack_ratio = _ratio_true([
            fast > slow
            for fast, slow in zip(ema9_vals[surf_start:], ema21_vals[surf_start:])
        ])
        price_above_ema21_ratio = _ratio_true([
            close > slow
            for close, slow in zip(closes[surf_start:], ema21_vals[surf_start:])
        ])
        ema21_rising_history = ema21 > ema21_vals[-surf_lookback]
        worst_ema21_break = min(
            _signed_pct(close, slow)
            for close, slow in zip(closes[surf_start:], ema21_vals[surf_start:])
            if slow
        )
        surf_history_confirm = (
            ema_stack_ratio >= cfg.surf_min_ema_stack_ratio
            and price_above_ema21_ratio >= cfg.surf_min_price_above_ema21_ratio
            and ema21_rising_history
            and worst_ema21_break >= -cfg.surf_max_ema21_break_pct
        )

        # SMAs
        sma50_vals = sma(closes, 50)
        sma200_vals = sma(closes, 200)
        sma50 = sma50_vals[-1]
        sma200 = sma200_vals[-1]

        # MACD confirmation
        _, _, hist = macd(closes)
        macd_hist_val = hist[-1] if len(hist) >= 1 else 0.0
        macd_hist_prev = hist[-3] if len(hist) >= 3 else 0.0

        # Conditions
        ema9_above_ema21 = ema9 > ema21
        emas_rising = (ema9 > ema9_prev) and (ema21 > ema21_prev)
        price_above_ema21 = price > ema21
        dist_to_ema9 = pct_above(price, ema9)
        dist_to_ema21 = pct_above(price, ema21)
        adr = adr_pct(bars)
        rel_vol = relative_volume(bars)
        volume_dryup = rel_vol < 0.8
        dv = dollar_volume(bars)
        macd_rising = macd_hist_val > macd_hist_prev
        macd_confirm = macd_hist_val > 0 or macd_rising

        # Surf EMA9/21 candidate — allow pullback to EMA9 (up to -1.5% below)
        # dist_to_ema9 is signed: negative = below EMA9, positive = above
        surf_pass = (
            ema9_above_ema21
            and emas_rising
            and surf_history_confirm
            and price_above_ema21
            and adr >= cfg.min_adr_pct
            and -1.5 <= dist_to_ema9 <= 3.0  # pullback-to-EMA9 zone
            and volume_dryup
            and macd_confirm
        )

        # Score — no flat bonus for passing (circular)
        score = 0
        if ema9_above_ema21: score += 25
        if emas_rising: score += 20
        if price_above_ema21: score += 15
        if surf_history_confirm: score += 15
        if adr >= cfg.min_adr_pct: score += 10
        if macd_confirm: score += 10
        if dist_to_ema9 <= 0: score += 5  # bonus for touching/undercutting EMA9
        score = max(0, min(100, score))

        # ── Only return rows with a confirmed setup ──
        if not surf_pass:
            continue

        notes_parts = []
        if surf_pass: notes_parts.append("Surf EMA9/21")
        if surf_history_confirm: notes_parts.append(f"surf{surf_lookback}d")
        if macd_confirm: notes_parts.append("MACD+")
        notes = " ".join(notes_parts)

        results.append(SurfResult(
            ticker=sym, price=price, pct_change=pct_chg,
            ema9=ema9, ema21=ema21, sma50=sma50, sma200=sma200,
            adr_pct=adr, rel_vol=rel_vol, dollar_vol=dv,
            dist_to_ema9_pct=dist_to_ema9, dist_to_ema21_pct=dist_to_ema21,
            macd_hist=macd_hist_val, macd_confirm=macd_confirm,
            ema9_above_ema21=ema9_above_ema21, emas_rising=emas_rising,
            price_above_ema21=price_above_ema21,
             surf_pass=surf_pass,
            entry_price=price,
            score=score, notes=notes,
        ))

    # Sort: surf_pass first, sma50_trend_pass next, score desc
    results.sort(key=lambda r: (
             0 if r.surf_pass else 1,
        -r.score,
    ))
    return results


def scan_confluence(
    universe: dict[str, DailyBars],
    cfg: SurfConfig | None = None,
) -> list[ConfluenceResult]:
    """Find constructive pullbacks and MA confluence before breakout."""
    if cfg is None:
        cfg = SurfConfig()

    results: list[ConfluenceResult] = []

    for sym, data in universe.items():
        bars = data.bars
        closes = [b.close for b in bars]
        n = len(closes)
        if n < cfg.sma200_trend_period + 20:
            continue

        price = closes[-1]
        if price <= 0:
            continue
        pct_chg = (price - closes[-2]) / closes[-2] * 100 if n >= 2 and closes[-2] else 0.0

        ema10_vals = ema(closes, 10)
        ema20_vals = ema(closes, 20)
        ema21_vals = ema(closes, 21)
        sma50_vals = sma(closes, 50)
        sma200_vals = sma(closes, 200)

        ema10 = ema10_vals[-1]
        ema20 = ema20_vals[-1]
        ema21 = ema21_vals[-1]
        sma50 = sma50_vals[-1]
        sma200 = sma200_vals[-1]

        ema20_prev = ema20_vals[-5] if len(ema20_vals) >= 5 else ema20
        sma50_prev = sma50_vals[-10] if len(sma50_vals) >= 10 else sma50

        macd_line, macd_signal, hist = macd(closes)
        macd_val = macd_line[-1] if macd_line else 0.0
        signal_val = macd_signal[-1] if macd_signal else 0.0
        hist_val = hist[-1] if hist else 0.0
        hist_prev = hist[-2] if len(hist) >= 2 else hist_val
        hist_rising = hist_val > hist_prev
        # Direction-based: histogram turning up is the signal, not MACD line level.
        # A valid pullback setup often has MACD slightly below zero but turning up.
        macd_bullish = hist_rising

        dist_ema10 = _signed_pct(price, ema10)
        dist_ema20 = _signed_pct(price, ema20)
        dist_ema21 = _signed_pct(price, ema21)
        dist_sma50 = _signed_pct(price, sma50)

        ma_cluster = [ema10, ema20, ema21, sma50]
        confluence_width = (max(ma_cluster) - min(ma_cluster)) / price * 100
        cluster_mid = sum(ma_cluster) / len(ma_cluster)
        dist_cluster = abs(_signed_pct(price, cluster_mid))

        r10 = range_pct(bars, 10)
        r20 = range_pct(bars, 20)
        rel_vol = relative_volume(bars)
        volume_dryup = rel_vol < 0.8
        dv = dollar_volume(bars)
        adr = adr_pct(bars)
        avg_vol_5 = avg_volume(bars, 5)
        avg_vol_20 = avg_volume(bars, 20)

        trend_ok = (
            price > sma200
            and sma50 > sma200
            and ema20 >= ema20_prev
            and sma50 >= sma50_prev
        )
        ema10_pullback = -2.0 <= dist_ema10 <= 3.0 and ema10 > ema20 and price > ema20
        ema20_pullback = -2.5 <= min(dist_ema20, dist_ema21) and max(dist_ema20, dist_ema21) <= 4.0 and price > sma50
        sma50_pullback = -3.0 <= dist_sma50 <= 5.0 and price > sma200 and sma50 > sma200
        ma_confluence = confluence_width <= 5.0 and dist_cluster <= 5.0
        compression = r10 <= 8.0 or r20 <= 12.0
        volume_dryup = rel_vol < 1.0 or (avg_vol_20 > 0 and avg_vol_5 < avg_vol_20)
        extended = price > ema10 and dist_ema10 >= 8.0

        if extended or price < sma200 or dist_sma50 < -3.0:
            continue

        setup_parts = []
        if ema10_pullback:
            setup_parts.append("EMA10")
        if ema20_pullback:
            setup_parts.append("EMA20/21")
        if sma50_pullback:
            setup_parts.append("SMA50")
        if ma_confluence:
            setup_parts.append("Confluence")

        if not trend_ok or not setup_parts or not (compression or volume_dryup):
            continue

        score = 0
        if trend_ok:
            score += 25
        if ma_confluence:
            score += 20
        if ema10_pullback or ema20_pullback:
            score += 15
        if sma50_pullback:
            score += 15
        if volume_dryup:
            score += 15
        if compression:
            score += 10
        if hist_rising:
            score += 5
        if macd_bullish:
            score += 5
        score = max(0, min(100, score))

        notes_parts = []
        if compression:
            notes_parts.append("tight range")
        if volume_dryup:
            notes_parts.append("volume dry-up")
        if hist_rising:
            notes_parts.append("MACD hist rising")
        if macd_bullish:
            notes_parts.append("MACD bullish")

        results.append(ConfluenceResult(
            ticker=sym,
            price=price,
            pct_change=pct_chg,
            setup_label="+".join(setup_parts),
            ema10=ema10,
            ema20=ema20,
            ema21=ema21,
            sma50=sma50,
            sma200=sma200,
            dist_ema10_pct=dist_ema10,
            dist_ema20_pct=dist_ema20,
            dist_ema21_pct=dist_ema21,
            dist_sma50_pct=dist_sma50,
            confluence_width_pct=confluence_width,
            range_10_pct=r10,
            range_20_pct=r20,
            rel_vol=rel_vol,
            dollar_vol=dv,
            adr_pct=adr,
            macd_hist=hist_val,
            macd_hist_rising=hist_rising,
            macd_bullish=macd_bullish,
            score=score,
            notes="; ".join(notes_parts),
        ))

    results.sort(key=lambda r: (-r.score, r.confluence_width_pct, -int(r.macd_hist_rising), r.ticker))
    return results


def format_txt(results: list[SurfResult], limit: int = 80) -> str:
    lines = []
    lines.append("SURF EMA9/21")
    lines.append("=" * 90)
    lines.append(f"{len(results)} candidates")
    lines.append(f"{'#':<9} {'Price':>6} {'Chg%':>5} {'EMA9':>7} {'EMA21':>7} {'ADR%':>5} {'RVol':>5} {'Score':>3} Notes")
    lines.append("-" * 70)
    for i, r in enumerate(results[:limit], 1):
        rtype = "[S]" if r.surf_pass else ""
        ticker = f"{r.ticker}{rtype}"
        lines.append(
            f"{i:>2} {ticker:<9} {r.price:>6.2f} {r.pct_change:>5.2f} "
            f"{r.ema9:>7.2f} {r.ema21:>7.2f} {r.adr_pct:>5.1f} {r.rel_vol:>5.2f} {r.score:>3} {r.notes}"
        )
    return chr(10).join(lines)


def format_csv(results: list[SurfResult]) -> str:
    lines = [
        "ticker,price,pct_change,ema9,ema21,sma50,sma200,adr_pct,rel_vol,"
        "dollar_vol,dist_ema9_pct,dist_ema21_pct,macd_hist,macd_confirm,"
        "ema9_above_ema21,emas_rising,price_above_ema21,surf_pass,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.pct_change:.2f},{r.ema9:.2f},{r.ema21:.2f},"
            f"{r.sma50:.2f},{r.sma200:.2f},{r.adr_pct:.2f},{r.rel_vol:.2f},"
            f"{r.dollar_vol:.0f},{r.dist_to_ema9_pct:.2f},{r.dist_to_ema21_pct:.2f},"
            f"{r.macd_hist:.6f},{int(r.macd_confirm)},{int(r.ema9_above_ema21)},"
            f"{int(r.emas_rising)},{int(r.price_above_ema21)},{int(r.surf_pass)},"
            f"{r.score},{r.notes}"
        )
    return "\n".join(lines)


def format_confluence_txt(results: list[ConfluenceResult], limit: int = 80) -> str:
    lines = []
    lines.append("SURF PULLBACK / MA CONFLUENCE WATCH")
    lines.append("=" * 132)
    lines.append(f"Total: {len(results)}  |  Showing top {limit}")
    lines.append(
        f"{'#':>4} {'Ticker':<8} {'Price':>8} {'Chg%':>6} {'Setup':<24} "
        f"{'D10%':>6} {'D20%':>6} {'D21%':>6} {'D50%':>6} {'MAWidth':>7} "
        f"{'R10%':>6} {'R20%':>6} {'RVol':>5} {'Score':>5} Notes"
    )
    lines.append("-" * 132)
    for i, r in enumerate(results[:limit], 1):
        lines.append(
            f"{i:>4} {r.ticker:<8} {r.price:>8.2f} {r.pct_change:>6.2f} {r.setup_label:<24} "
            f"{r.dist_ema10_pct:>6.2f} {r.dist_ema20_pct:>6.2f} {r.dist_ema21_pct:>6.2f} "
            f"{r.dist_sma50_pct:>6.2f} {r.confluence_width_pct:>7.2f} "
            f"{r.range_10_pct:>6.2f} {r.range_20_pct:>6.2f} {r.rel_vol:>5.2f} "
            f"{r.score:>5} {r.notes}"
        )
    lines.append("")
    lines.append("This is a watchlist, not a breakout trigger. Confirm price action and risk/reward manually.")
    return "\n".join(lines)


def format_confluence_csv(results: list[ConfluenceResult]) -> str:
    lines = [
        "ticker,price,pct_change,setup_label,ema10,ema20,ema21,sma50,sma200,"
        "dist_ema10_pct,dist_ema20_pct,dist_ema21_pct,dist_sma50_pct,"
        "confluence_width_pct,range_10_pct,range_20_pct,rel_vol,dollar_vol,adr_pct,"
        "macd_hist,macd_hist_rising,macd_bullish,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.pct_change:.2f},{r.setup_label},"
            f"{r.ema10:.2f},{r.ema20:.2f},{r.ema21:.2f},{r.sma50:.2f},{r.sma200:.2f},"
            f"{r.dist_ema10_pct:.2f},{r.dist_ema20_pct:.2f},{r.dist_ema21_pct:.2f},"
            f"{r.dist_sma50_pct:.2f},{r.confluence_width_pct:.2f},{r.range_10_pct:.2f},"
            f"{r.range_20_pct:.2f},{r.rel_vol:.2f},{r.dollar_vol:.0f},{r.adr_pct:.2f},"
            f"{r.macd_hist:.6f},{int(r.macd_hist_rising)},{int(r.macd_bullish)},"
            f"{r.score},{r.notes}"
        )
    return "\n".join(lines)
