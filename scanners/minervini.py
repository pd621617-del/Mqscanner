"""
Minervini SEPA scanner — cache-only, technical-only fallback.

Finds technical trend leaders near proper setup areas.
Runs technical-only when fundamentals are unavailable.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from models import DailyBars
from indicators import (
    sma, ema, macd, adr_pct, avg_volume, dollar_volume,
    pct_above, pct_below,
)
from indicators_weekly import weekly_trend_check

logger = logging.getLogger(__name__)


@dataclass
class MinerviniConfig:
    min_price: float = 10.0
    min_dollar_vol: float = 50_000_000
    min_bars: int = 252
    stop_distance_max_pct: float = 4.0
    min_adr_pct: float = 3.0
    pct_above_52w_low_min: float = 40.0
    pct_below_52w_high_max: float = 15.0
    # Fundamental gates (Minervini methodology)
    min_eps_growth_yoy: float = 20.0      # EPS growth >20% YoY
    min_revenue_growth_yoy: float = 15.0  # Revenue growth >15% YoY
    use_fundamentals: bool = True          # Apply EPS/revenue filters when metadata available
    require_fundamentals: bool = False     # If True, reject stocks with missing fundamental data
    require_weekly_trend: bool = True      # Require weekly trend confirmation for Strict SEPA
    # Extended SEPA gates (canonical — config.py versions are deprecated)
    base_tightness_max_pct: float = 15.0
    max_pct_below_52w_high: float = 20.0
    max_extended_pct_above_ema20: float = 30.0
    # VCP / Base Structure (Minervini SEPA)
    base_weeks_min: int = 8               # Min base depth (weeks)
    base_weeks_max: int = 24              # Max base depth (weeks)
    contractions_min: int = 1             # Min VCP contractions
    contractions_max: int = 6             # Max VCP contractions
    breakout_vol_ratio_min: float = 1.2   # Breakout volume vs recent avg
    base_depth_max_pct: float = 60.0      # Max price decline from base high


@dataclass
class MinerviniResult:
    ticker: str
    price: float
    sma50: float
    sma150: float
    sma200: float
    sma200_rising: bool
    trend_pass: bool          # strict: price > SMA50 > SMA150 > SMA200
    tier: str                 # "Strict SEPA" or "Technical Watch"
    adr_pct: float
    rel_vol: float
    dollar_vol: float
    pct_above_52w_low: float
    pct_below_52w_high: float
    stop_5d: float
    stop_distance_pct: float
    entry_price: float
    score: int
    macd_hist: float = 0.0
    macd_bullish: bool = False
    hist_rising: bool = False
    has_fundamentals: bool = False
    eps_growth_yoy: float | None = None
    revenue_growth_yoy: float | None = None
    base_weeks: int = 0       # Weeks of base consolidation
    contractions: int = 0     # VCP contraction count
    breakout_vol_ratio: float = 0.0  # Volume surge at breakout
    base_depth_pct: float = 0.0      # Price decline from base high
    notes: str = ""
    # Extended fields from update
    rs_rank: int = 0
    earnings_flag: bool = False
    weekly_trend_pass: bool = False
    w_sma10: float = 0.0
    w_sma40: float = 0.0
    suggested_shares: int = 0
    suggested_exposure: float = 0.0


def scan(
    universe: dict[str, DailyBars],
    cfg: MinerviniConfig | None = None,
    metadata: dict[str, dict] | None = None,
) -> list[MinerviniResult]:
    """Run Minervini scanner. Two tiers: Strict SEPA and Technical Watch.

    When metadata is provided, applies EPS and revenue growth filters.
    Falls back to technical-only when metadata is unavailable.
    """
    if cfg is None:
        cfg = MinerviniConfig()
    if metadata is None:
        metadata = {}

    results: list[MinerviniResult] = []

    for sym, data in universe.items():
        bars = data.bars
        n = len(bars)
        if n < cfg.min_bars:
            continue

        earnings_flag = False
        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        lows = [b.low for b in bars]
        vols = [b.volume for b in bars]

        price = closes[-1]

        # SMAs
        sma50_vals = sma(closes, 50)
        sma150_vals = sma(closes, 150)
        sma200_vals = sma(closes, 200)
        sma50 = sma50_vals[-1]
        sma150 = sma150_vals[-1]
        sma200 = sma200_vals[-1]

        # SMA200 rising: compare current vs 22 days ago
        sma200_22ago = sum(closes[-222:-22]) / 200 if n >= 222 else sma200
        sma200_rising = sma200 > sma200_22ago

        # Trend template (strict)
        strict_trend = price > sma50 > sma150 > sma200 and sma200_rising
        # Relaxed trend for Technical Watch
        relaxed_trend = price > sma50 > sma200 and sma200_rising

        # 52-week metrics
        high_52w = max(closes[-252:])
        low_52w = min(closes[-252:])
        pct_above_low = (price - low_52w) / low_52w * 100
        pct_below_high = (high_52w - price) / high_52w * 100
        pct_below_high = (high_52w - price) / high_52w * 100

        # Stop: 5-day low
        stop_5d = min(lows[-5:])
        stop_dist = (price - stop_5d) / price * 100

        # ADR / volume / dollar vol
        adr = adr_pct(bars)
        avg_vol = avg_volume(bars)
        dv = dollar_volume(bars)
        rel_vol = vols[-1] / avg_vol if avg_vol > 0 else 0.0

        # ADR gate — both tiers require minimum volatility; low-ADR stocks are not momentum candidates
        if adr < cfg.min_adr_pct:
            continue

        # ── Trend conditions for Strict SEPA ──
        trend_pass = (
            strict_trend
            and pct_above_low >= cfg.pct_above_52w_low_min
            and pct_below_high <= cfg.pct_below_52w_high_max
            and stop_dist <= cfg.stop_distance_max_pct
        )


        # ── VCP / Base Structure Analysis (Minervini SEPA) ──
        base_weeks = 0
        contractions = 0
        breakout_vol_ratio = 0.0
        base_depth_pct = 0.0
        base_high = price  # default if no base found
        entry_price = price

        # Find consolidation base: look back 8-24 weeks (40-120 trading days)
        base_lookback_days = range(40, min(120, n - 5))
        best_base = None  # (lookback, depth, contractions, vol_surge, base_high)

        for lookback in base_lookback_days:
            base_period = bars[-lookback-5:-5]
            if len(base_period) < 20:
                continue
            base_high = max(b.high for b in base_period)
            base_low = min(b.low for b in base_period)

            local_depth = (base_high - base_low) / base_high * 100
            if local_depth > cfg.base_depth_max_pct:
                continue

            # Count contractions: lower low + lower volume in weekly chunks
            contract_count = 0
            prev_price_low = float('inf')
            prev_vol_low = float('inf')
            chunk_size = 5  # 1 week
            for i in range(0, len(base_period) - chunk_size, chunk_size):
                chunk = base_period[i:i+chunk_size]
                if len(chunk) < 3:
                    continue
                chunk_low = min(b.low for b in chunk)
                chunk_vol = sum(b.volume for b in chunk) / len(chunk)
                if chunk_low < prev_price_low and chunk_vol < prev_vol_low:
                    contract_count += 1
                prev_price_low = chunk_low
                prev_vol_low = chunk_vol

            if contract_count >= cfg.contractions_min and contract_count <= cfg.contractions_max:
                breakout_period = bars[-5:]
                breakout_avg_vol = sum(b.volume for b in breakout_period) / len(breakout_period)
                base_avg_vol = sum(b.volume for b in base_period) / len(base_period)
                vol_surge = breakout_avg_vol / base_avg_vol if base_avg_vol > 0 else 0.0
                if vol_surge >= cfg.breakout_vol_ratio_min:
                    # Pullback from base high: accept 3–35%.
                    # 3% floor avoids stocks still running; 35% cap avoids broken bases.
                    # Previous [10–30%] was rejecting stocks sitting right at pivot (< 10%).
                    pullback_pct = (base_high - price) / base_high * 100
                    if pullback_pct < 3.0 or pullback_pct > 35.0:
                        continue
                    # Volume on recent 5 days should not be 2× above base (distribution flag)
                    pullback_period = bars[-5:]
                    base_volume_avg = sum(b.volume for b in base_period) / len(base_period)
                    pullback_volume_avg = sum(b.volume for b in pullback_period) / len(pullback_period)
                    if pullback_volume_avg > base_volume_avg * 2.0:
                        continue
                    if best_base is None or local_depth < best_base[1]:
                        best_base = (lookback, local_depth, contract_count, vol_surge, base_high)

        if best_base:
            base_weeks = best_base[0] // 5
            base_depth_pct = best_base[1]
            contractions = best_base[2]
            breakout_vol_ratio = best_base[3]
            base_high = best_base[4]
            # Entry price: consolidation breakout level
            entry_price = base_high

        # VCP gate: require valid base structure for Strict SEPA
        vcp_pass = (
            base_weeks >= cfg.base_weeks_min
            and contractions >= cfg.contractions_min
            and breakout_vol_ratio >= cfg.breakout_vol_ratio_min
        )

        # ── Fundamental gates (Minervini methodology) ──
        fund_data = metadata.get(sym, {})
        has_fundamentals = bool(fund_data)
        eps_growth: float | None = None
        rev_growth: float | None = None
        fundamental_pass = True

        if has_fundamentals and cfg.use_fundamentals:
            eps_raw = fund_data.get("eps_growth_yoy") or fund_data.get("epsGrowthYoy")
            rev_raw = fund_data.get("revenue_growth_yoy") or fund_data.get("revenueGrowthYoy")
            if eps_raw is not None:
                eps_growth = float(eps_raw) * 100  # Stored as decimal, display as %
                if eps_growth < cfg.min_eps_growth_yoy:
                    fundamental_pass = False
            if rev_raw is not None:
                rev_growth = float(rev_raw) * 100
                if rev_growth < cfg.min_revenue_growth_yoy:
                    fundamental_pass = False

        # ── Weekly trend confirmation (Minervini: weekly is primary filter) ──
        if cfg.require_weekly_trend:
            wtc = weekly_trend_check(bars)
            w_trend_pass     = wtc["weekly_trend_pass"]
            w_sma10_val      = wtc["w_sma10"]
            w_sma40_val      = wtc["w_sma40"]
            score_bonus_weekly = 10 if w_trend_pass else 0
            parts_weekly     = [wtc["w_trend_note"]]
        else:
            w_trend_pass, w_sma10_val, w_sma40_val = True, 0.0, 0.0
            score_bonus_weekly = 0
            parts_weekly = []

        # Determine tiers
        strict_sepa = trend_pass and vcp_pass and fundamental_pass and w_trend_pass
        # Technical Watch: full strict trend required (not just relaxed), tighter proximity gates,
        # and a light fundamental check — stocks with both deeply negative EPS and revenue are excluded.
        # Tech Watch fundamental check: reject if either EPS OR revenue is significantly negative.
        # Uses OR so a single bad metric (e.g. AA: EPS -22%) is enough to exclude.
        # No data = passes (we don't penalise unknowns).
        tw_fund_ok = True
        if has_fundamentals and cfg.use_fundamentals:
            if eps_growth is not None and eps_growth < -15.0:
                tw_fund_ok = False
            if rev_growth is not None and rev_growth < -10.0:
                tw_fund_ok = False

        tech_watch = (
            strict_trend                   # full MA stack — same as Strict SEPA
            and not strict_sepa
            and pct_above_low >= 40.0      # strong prior advance (matches Strict SEPA minimum)
            and pct_below_high <= 20.0     # within 20% of 52w high (was 25%)
            and stop_dist <= 4.0           # tight stop (was 5%)
            and adr >= cfg.min_adr_pct     # minimum volatility — filters slow movers
            and tw_fund_ok
        )

        if not (strict_sepa or tech_watch):
            continue

        tier = "Strict SEPA" if strict_sepa else "Technical Watch"

        # Score — Strict SEPA starts at 60, Technical Watch at 40.
        # Additional points reward setup quality; reaching 90+ requires fundamentals + VCP + proximity.
        score = 60 if tier == "Strict SEPA" else 40
        # 52w high proximity: closer = better setup
        score += 15 if pct_below_high <= 10 else 10 if pct_below_high <= 15 else 5
        # Stop tightness: smaller risk = higher quality entry
        score += 10 if stop_dist <= 2 else 7 if stop_dist <= 3 else 3
        # Volume quality
        score += 5 if rel_vol >= 1.5 else 2 if rel_vol >= 1.0 else 0
        score += 5 if dv >= 500_000_000 else 3 if dv >= 100_000_000 else 0
        # Fundamental strength (Strict SEPA already required fund_pass, reward degree)
        if eps_growth is not None and eps_growth >= 30:
            score += 5
        # Weekly trend confirmation
        score += score_bonus_weekly
        score = min(100, score)

        notes_parts = [f"tier={tier}"]
        if strict_trend: notes_parts.append("trend+")
        if sma200_rising: notes_parts.append("200R")
        if adr >= cfg.min_adr_pct: notes_parts.append(f"adr{adr:.1f}%")
        if eps_growth is not None: notes_parts.append(f"EPS{eps_growth:.1f}%")
        if rev_growth is not None: notes_parts.append(f"Rev{rev_growth:.1f}%")
        if contractions > 0: notes_parts.append(f"VCP{contractions}c w{base_weeks}")
        if earnings_flag: notes_parts.append("⚠ earnings")
        notes_parts.extend(parts_weekly)
        notes = " ".join(notes_parts)

        # MACD context (secondary, non-blocking)
        macd_line, sig_line, hist_vals = macd(closes)
        mh = hist_vals[-1] if len(hist_vals) >= 1 else 0.0
        mb = len(macd_line) >= 2 and macd_line[-1] > sig_line[-1] > 0 and mh > 0
        hr = len(hist_vals) >= 2 and mh > hist_vals[-2]

        # ── Position sizing ($1500 risk budget) ──────────────────────────
        RISK_BUDGET = 1500.0
        risk_per_share = price * stop_dist / 100.0
        if risk_per_share > 0:
            suggested_shares   = int(RISK_BUDGET / risk_per_share)
            suggested_exposure = round(suggested_shares * price, 2)
        else:
            suggested_shares, suggested_exposure = 0, 0.0

        results.append(MinerviniResult(
            ticker=sym, price=price, sma50=sma50, sma150=sma150, sma200=sma200,
            sma200_rising=sma200_rising, trend_pass=strict_trend, tier=tier,
            adr_pct=adr, rel_vol=rel_vol, dollar_vol=dv,
            base_weeks=base_weeks, contractions=contractions,
            breakout_vol_ratio=breakout_vol_ratio, base_depth_pct=base_depth_pct,
            entry_price=entry_price,
            pct_above_52w_low=pct_above_low, pct_below_52w_high=pct_below_high,
            stop_5d=stop_5d, stop_distance_pct=stop_dist,
            score=score, has_fundamentals=has_fundamentals, eps_growth_yoy=eps_growth, revenue_growth_yoy=rev_growth,
            macd_hist=mh, macd_bullish=mb, hist_rising=hr, notes=notes,
            # Extended fields
            rs_rank=0,  # Will be populated by scan.py if available
            earnings_flag=bool(earnings_flag) if 'earnings_flag' in locals() else False,
            weekly_trend_pass=w_trend_pass,
            w_sma10=w_sma10_val,
            w_sma40=w_sma40_val,
            suggested_shares=suggested_shares,
            suggested_exposure=suggested_exposure,
        ))

    results.sort(key=lambda r: (0 if r.tier == "Strict SEPA" else 1, -r.score))
    return results


def _fmt_row(i: int, r: MinerviniResult) -> str:
    fund = ""
    if r.eps_growth_yoy and r.eps_growth_yoy > 0:     fund += f"E{r.eps_growth_yoy:.0f}"
    if r.revenue_growth_yoy and r.revenue_growth_yoy > 0: fund += f"R{r.revenue_growth_yoy:.0f}"
    vcp  = f"{r.contractions}c/{r.base_weeks}w" if r.contractions > 0 else ""
    earn = "⚠" if r.earnings_flag else ""
    wtag = "W✓" if r.weekly_trend_pass else "W✗"
    size = f"{r.suggested_shares}sh/${r.suggested_exposure/1000:.1f}k" if r.suggested_shares > 0 else ""
    return (
        f"{i:>3} {r.ticker+earn:<9} {r.price:>7.2f} {r.entry_price:>7.2f} "
        f"{r.adr_pct:>5.1f} {r.stop_distance_pct:>6.1f} {r.pct_below_52w_high:>6.1f} "
        f"{r.rs_rank:>4} {wtag:<3} {fund:<8} {vcp:<9} {size:<14} {r.score:>3}"
    )


def format_txt(results: list[MinerviniResult], limit: int = 50) -> str:
    lines = []
    lines.append('MINERVINI SEPA')
    lines.append('=' * 100)
    lines.append(f'{len(results)} candidates')
    hdr = (f"{'#':<3} {'Ticker':<9} {'Price':>7} {'Entry':>7} {'ADR%':>5} "
           f"{'Stop%':>6} {'52wH%':>6} {'RS':>4} {'W':>3} {'Fund':<8} "
           f"{'VCP':<9} {'Size':<14} {'Sc':>3}")
    lines.append(hdr)
    lines.append('-' * 110)
    for i, r in enumerate(results[:limit], 1):
        lines.append(_fmt_row(i, r))
    return chr(10).join(lines)


def format_csv(results: list[MinerviniResult]) -> str:
    lines = [
        "ticker,price,sma50,sma150,sma200,sma200_rising,trend_pass,"
        "adr_pct,rel_vol,dollar_vol_20d,pct_above_52w_low,pct_below_52w_high,"
        "stop_5d,stop_distance_pct,score,has_fundamentals,eps_growth_yoy,revenue_growth_yoy,notes,"
        "weekly_trend_pass,w_sma10,w_sma40,suggested_shares,suggested_exposure"
    ]
    for r in results:
        eps = f"{r.eps_growth_yoy:.1f}" if r.eps_growth_yoy is not None else ""
        rev = f"{r.revenue_growth_yoy:.1f}" if r.revenue_growth_yoy is not None else ""
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.sma50:.2f},{r.sma150:.2f},{r.sma200:.2f},"
            f"{int(r.sma200_rising)},{int(r.trend_pass)},{r.adr_pct:.2f},{r.rel_vol:.2f},"
            f"{r.dollar_vol:.0f},{r.pct_above_52w_low:.2f},{r.pct_below_52w_high:.2f},"
            f"{r.stop_5d:.2f},{r.stop_distance_pct:.2f},{r.score},{int(r.has_fundamentals)},"
            f"{eps},{rev},{r.notes},"
            f"{int(r.weekly_trend_pass)},{r.w_sma10:.2f},{r.w_sma40:.2f},{r.suggested_shares},{r.suggested_exposure:.2f}"
        )
    return "\n".join(lines)