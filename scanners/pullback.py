"""Pullback Confluence / Tight-Risk scanner.

This is separate from Surf. Surf looks for stocks already riding EMA9/EMA21.
This scanner looks for low-risk pullbacks into stacked daily support:
EMA9/10/20/21, SMA50, prior swing high retest, and anchored VWAP.
"""
from __future__ import annotations

from dataclasses import dataclass

from indicators import adr_pct, avg_volume, dollar_volume, ema, macd, range_pct, relative_volume, sma
from models import DailyBars


@dataclass
class PullbackConfig:
    min_bars: int = 220
    min_dollar_vol: float = 50_000_000
    min_price: float = 5.0
    support_proximity_pct: float = 3.0
    max_stop_distance_pct: float = 3.5
    max_daily_extension_pct: float = 6.0
    max_distribution_days_10: int = 1
    max_range_10_pct: float = 8.0
    max_range_20_pct: float = 12.0
    min_range_20_pct: float = 12.0        # Minimum 20d range to filter acquired/flat stocks
    min_support_cluster_count: int = 2
    # New: breach filters to avoid stocks that recently violated key averages
    max_ema9_breach_pct: float = 2.0     # max allowed % below EMA9 in lookback
    max_sma50_breach_pct: float = 2.0    # max allowed % below SMA50 in lookback
    breach_lookback_days: int = 10       # lookback window (days) to check for breaches


@dataclass
class PullbackResult:
    ticker: str
    price: float
    pct_change: float
    setup_label: str
    ema9: float
    ema10: float
    ema20: float
    ema21: float
    sma50: float
    sma200: float
    anchored_vwap: float
    prior_swing_high: float
    dist_ema9_pct: float
    dist_ema10_pct: float
    dist_ema21_pct: float
    dist_sma50_pct: float
    dist_avwap_pct: float
    dist_prior_swing_pct: float
    support_cluster_count: int
    estimated_stop_pct: float
    range_10_pct: float
    range_20_pct: float
    rel_vol: float
    dollar_vol: float
    adr_pct: float
    distribution_days_10: int
    volume_dryup: bool
    compression: bool
    reclaiming: bool
    range_20d_pct: float
    macd_hist: float
    macd_hist_rising: bool
    score: int
    notes: str = ""


def scan(universe: dict[str, DailyBars], cfg: PullbackConfig | None = None) -> list[PullbackResult]:
    if cfg is None:
        cfg = PullbackConfig()

    results: list[PullbackResult] = []

    for sym, data in universe.items():
        bars = data.bars
        closes = [b.close for b in bars]
        if len(bars) < cfg.min_bars:
            continue

        price = closes[-1]
        if price < cfg.min_price:
            continue
        
        dv = dollar_volume(bars)
        if dv < cfg.min_dollar_vol:
            continue

        pct_chg = (price - closes[-2]) / closes[-2] * 100 if len(closes) >= 2 and closes[-2] else 0.0

        ema9_vals = ema(closes, 9)
        ema10_vals = ema(closes, 10)
        ema20_vals = ema(closes, 20)
        ema21_vals = ema(closes, 21)
        sma50_vals = sma(closes, 50)
        sma200_vals = sma(closes, 200)

        # Breach filters: reject if stock was too far below EMA9 or SMA50 recently
        if len(closes) >= cfg.breach_lookback_days:
            recent_closes = closes[-cfg.breach_lookback_days:]
            recent_ema9 = ema9_vals[-cfg.breach_lookback_days:]
            recent_sma50 = sma50_vals[-cfg.breach_lookback_days:]
            ema9_breaches = [(c - e) / e * 100.0 for c, e in zip(recent_closes, recent_ema9) if c < e]
            sma50_breaches = [(c - s) / s * 100.0 for c, s in zip(recent_closes, recent_sma50) if c < s]
            if ema9_breaches and min(ema9_breaches) < -cfg.max_ema9_breach_pct:
                continue
            if sma50_breaches and min(sma50_breaches) < -cfg.max_sma50_breach_pct:
                continue

        ema9_now = ema9_vals[-1]
        ema10_now = ema10_vals[-1]
        ema20_now = ema20_vals[-1]
        ema21_now = ema21_vals[-1]
        sma50_now = sma50_vals[-1]
        sma200_now = sma200_vals[-1]

        ema9_prev = ema9_vals[-5]
        ema20_prev = ema20_vals[-5]
        sma50_prev = sma50_vals[-10]

        prior_swing_high, swing_idx = _prior_swing_high(bars)
        anchored_vwap = _anchored_vwap(bars, swing_idx) if swing_idx >= 0 else 0.0

        dist_ema9 = _signed_pct(price, ema9_now)
        dist_ema10 = _signed_pct(price, ema10_now)
        dist_ema20 = _signed_pct(price, ema20_now)
        dist_ema21 = _signed_pct(price, ema21_now)
        dist_sma50 = _signed_pct(price, sma50_now)
        dist_avwap = _signed_pct(price, anchored_vwap) if anchored_vwap else 99.0
        dist_prior = _signed_pct(price, prior_swing_high) if prior_swing_high else 99.0

        supports = {
            "EMA9": dist_ema9,
            "EMA10": dist_ema10,
            "EMA20": dist_ema20,
            "EMA21": dist_ema21,
            "SMA50": dist_sma50,
            "AVWAP": dist_avwap,
            "PriorHigh": dist_prior,
        }
        support_cluster = sum(1 for dist in supports.values() if abs(dist) <= cfg.support_proximity_pct)

        avg_vol_5 = avg_volume(bars, 5)
        avg_vol_20 = avg_volume(bars, 20)
        rel_vol = relative_volume(bars)
        volume_dryup = rel_vol < 1.0 or (avg_vol_20 > 0 and avg_vol_5 < avg_vol_20)

        r10 = range_pct(bars, 10)
        r20 = range_pct(bars, 20)
        compression = r10 <= cfg.max_range_10_pct or r20 <= cfg.max_range_20_pct

        # Reject acquired/flat stocks: must show real swing movement (min 20-day range)
        low_20 = min(b.low for b in bars[-20:])
        high_20 = max(b.high for b in bars[-20:])
        range_20d = (high_20 - low_20) / price * 100 if price > 0 else 0
        not_acquired = range_20d >= cfg.min_range_20_pct

        pullback_low = min(b.low for b in bars[-5:])
        estimated_stop = (price - pullback_low) / price * 100
        distribution_days = _distribution_days(bars, avg_vol_20, 10)

        latest = bars[-1]
        latest_range = latest.high - latest.low
        close_position = (latest.close - latest.low) / latest_range if latest_range > 0 else 0.5
        green_reversal = latest.close > latest.open and close_position >= 0.55
        reclaiming = price >= ema9_now or price >= ema10_now or green_reversal

        _, _, hist = macd(closes)
        hist_val = hist[-1] if hist else 0.0
        hist_prev = hist[-2] if len(hist) >= 2 else hist_val
        hist_rising = hist_val > hist_prev

        trend_ok = (
            price > sma200_now
            and sma50_now > sma200_now
            and ema9_now >= ema9_prev
            and ema20_now >= ema20_prev
            and sma50_now >= sma50_prev
        )
        not_extended = not (price > ema10_now and dist_ema10 > cfg.max_daily_extension_pct)
        tight_risk = estimated_stop <= cfg.max_stop_distance_pct
        controlled = distribution_days <= cfg.max_distribution_days_10

        ema_pullback = (
            -2.0 <= min(dist_ema9, dist_ema10, dist_ema20, dist_ema21)
            and max(dist_ema9, dist_ema10, dist_ema20, dist_ema21) <= 4.0
        )
        sma50_pullback = -3.0 <= dist_sma50 <= 5.0
        prior_retest = abs(dist_prior) <= cfg.support_proximity_pct and price >= prior_swing_high * 0.97
        avwap_retest = abs(dist_avwap) <= cfg.support_proximity_pct

        if not (
            trend_ok
            and not_extended
            and tight_risk
            and controlled
            and reclaiming
            and support_cluster >= cfg.min_support_cluster_count
            and not_acquired
            and (ema_pullback or sma50_pullback or prior_retest or avwap_retest)
            and volume_dryup
        ):
            continue

        setup_parts = []
        if ema_pullback:
            setup_parts.append("DailyEMA")
        if sma50_pullback:
            setup_parts.append("SMA50")
        if prior_retest:
            setup_parts.append("PriorHighRetest")
        if avwap_retest:
            setup_parts.append("AVWAP")

        score = 0
        if trend_ok:
            score += 25
        if support_cluster >= 3:
            score += 20
        elif support_cluster >= 2:
            score += 12
        if tight_risk:
            score += 20
        if volume_dryup:
            score += 15
        if compression:
            score += 10
        if reclaiming:
            score += 10
        if prior_retest or avwap_retest:
            score += 10
        if hist_rising:
            score += 5
        score = max(0, min(100, score))

        notes = []
        notes.append(f"{support_cluster} supports")
        notes.append(f"stop~{estimated_stop:.1f}%")
        if volume_dryup:
            notes.append("volume dry-up")
        if compression:
            notes.append("tight range")
        if controlled:
            notes.append("controlled selling")
        if reclaiming:
            notes.append("reclaim/turn")
        if hist_rising:
            notes.append("MACD hist rising")

        results.append(PullbackResult(
            ticker=sym,
            price=price,
            pct_change=pct_chg,
            setup_label="+".join(setup_parts),
            ema9=ema9_now,
            ema10=ema10_now,
            ema20=ema20_now,
            ema21=ema21_now,
            sma50=sma50_now,
            sma200=sma200_now,
            anchored_vwap=anchored_vwap,
            prior_swing_high=prior_swing_high,
            dist_ema9_pct=dist_ema9,
            dist_ema10_pct=dist_ema10,
            dist_ema21_pct=dist_ema21,
            dist_sma50_pct=dist_sma50,
            dist_avwap_pct=dist_avwap,
            dist_prior_swing_pct=dist_prior,
            support_cluster_count=support_cluster,
            estimated_stop_pct=estimated_stop,
            range_10_pct=r10,
            range_20_pct=r20,
            range_20d_pct=range_20d,
            rel_vol=rel_vol,
            dollar_vol=dv,
            adr_pct=adr_pct(bars),
            distribution_days_10=distribution_days,
            volume_dryup=volume_dryup,
            compression=compression,
            reclaiming=reclaiming,
            macd_hist=hist_val,
            macd_hist_rising=hist_rising,
            score=score,
            notes="; ".join(notes),
        ))

    results.sort(key=lambda r: (-r.score, r.estimated_stop_pct, -r.support_cluster_count, r.ticker))
    return results


def format_txt(results: list[PullbackResult], limit: int = 80) -> str:
    lines = []
    lines.append("PULLBACK CONFLUENCE / TIGHT-RISK WATCH")
    lines.append("=" * 152)
    lines.append(f"Total: {len(results)}  |  Showing top {limit}")
    lines.append(
        f"{'#':>4} {'Ticker':<8} {'Price':>8} {'Chg%':>6} {'Setup':<28} "
        f"{'D9%':>6} {'D21%':>6} {'D50%':>6} {'VWAP%':>7} {'Swg%':>7} "
        f"{'Supp':>4} {'Stop%':>6} {'RVol':>5} {'Score':>5} Notes"
    )
    lines.append("-" * 152)
    for i, r in enumerate(results[:limit], 1):
        lines.append(
            f"{i:>4} {r.ticker:<8} {r.price:>8.2f} {r.pct_change:>6.2f} {r.setup_label:<28} "
            f"{r.dist_ema9_pct:>6.2f} {r.dist_ema21_pct:>6.2f} {r.dist_sma50_pct:>6.2f} "
            f"{r.dist_avwap_pct:>7.2f} {r.dist_prior_swing_pct:>7.2f} "
            f"{r.support_cluster_count:>4} {r.estimated_stop_pct:>6.2f} {r.rel_vol:>5.2f} "
            f"{r.score:>5} {r.notes}"
        )
    lines.append("")
    lines.append("Daily anchored VWAP is calculated from the prior swing-high anchor using cached daily OHLCV.")
    return "\n".join(lines)


def format_csv(results: list[PullbackResult]) -> str:
    lines = [
        "ticker,price,pct_change,setup_label,ema9,ema10,ema20,ema21,sma50,sma200,"
        "anchored_vwap,prior_swing_high,dist_ema9_pct,dist_ema10_pct,dist_ema21_pct,"
        "dist_sma50_pct,dist_avwap_pct,dist_prior_swing_pct,support_cluster_count,"
        "estimated_stop_pct,range_10_pct,range_20_pct,rel_vol,dollar_vol,adr_pct,"
        "distribution_days_10,volume_dryup,compression,reclaiming,macd_hist,macd_hist_rising,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.pct_change:.2f},{r.setup_label},"
            f"{r.ema9:.2f},{r.ema10:.2f},{r.ema20:.2f},{r.ema21:.2f},{r.sma50:.2f},{r.sma200:.2f},"
            f"{r.anchored_vwap:.2f},{r.prior_swing_high:.2f},{r.dist_ema9_pct:.2f},{r.dist_ema10_pct:.2f},"
            f"{r.dist_ema21_pct:.2f},{r.dist_sma50_pct:.2f},{r.dist_avwap_pct:.2f},{r.dist_prior_swing_pct:.2f},"
            f"{r.support_cluster_count},{r.estimated_stop_pct:.2f},{r.range_10_pct:.2f},{r.range_20_pct:.2f},"
            f"{r.rel_vol:.2f},{r.dollar_vol:.0f},{r.adr_pct:.2f},{r.distribution_days_10},"
            f"{int(r.volume_dryup)},{int(r.compression)},{int(r.reclaiming)},"
            f"{r.macd_hist:.6f},{int(r.macd_hist_rising)},{r.score},{r.notes}"
        )
    return "\n".join(lines)


def _signed_pct(value: float, reference: float) -> float:
    if reference == 0:
        return 0.0
    return (value - reference) / reference * 100


def _prior_swing_high(bars: list, lookback: int = 80, exclude: int = 5) -> tuple[float, int]:
    if len(bars) <= exclude + 10:
        return 0.0, -1
    start = max(0, len(bars) - lookback - exclude)
    end = len(bars) - exclude
    window = bars[start:end]
    if not window:
        return 0.0, -1
    best_offset, best_bar = max(enumerate(window), key=lambda item: item[1].high)
    return best_bar.high, start + best_offset


def _anchored_vwap(bars: list, anchor_idx: int) -> float:
    if anchor_idx < 0 or anchor_idx >= len(bars):
        return 0.0
    pv_sum = 0.0
    vol_sum = 0.0
    for b in bars[anchor_idx:]:
        typical_price = (b.high + b.low + b.close) / 3
        pv_sum += typical_price * b.volume
        vol_sum += b.volume
    return pv_sum / vol_sum if vol_sum > 0 else 0.0


def _distribution_days(bars: list, avg_vol_20: float, lookback: int = 10) -> int:
    count = 0
    for b in bars[-lookback:]:
        day_range = b.high - b.low
        close_position = (b.close - b.low) / day_range if day_range > 0 else 0.5
        if b.close < b.open and b.volume > avg_vol_20 and close_position < 0.40:
            count += 1
    return count
