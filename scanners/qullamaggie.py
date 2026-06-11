"""Qullamaggie EP + Parabolic Short + Breakout/Flag scanner — cache-only.

EP: gap+volume expansion from tight consolidation base.
Parabolic Short: prior climax run collapsed — short the rollover.
Breakout/Flag: correct pole/flag separation with 30%+ prior advance gate.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from models import DailyBars
from indicators import (
    ema, adr_pct, avg_volume, dollar_volume,
)

logger = logging.getLogger(__name__)


@dataclass
class QullConfig:
    min_price: float = 5.0
    min_dollar_vol: float = 50_000_000
    min_bars: int = 200

    # EP
    ep_gap_threshold: float = 5.0        # minimum gap %
    ep_vol_surge_min: float = 1.5        # volume vs 20-day avg
    ep_base_max_range: float = 50.0      # max base range %
    max_pivot_extension: float = 3.0     # max % above pivot to buy

    # Parabolic Short
    para_climax_min_gain: float = 50.0   # minimum climax run gain % in ≤20 bars
    para_rollover_min: float = 25.0      # minimum % rollover from climax peak

    # Breakout/Flag
    breakout_flag_min_days: int = 5      # minimum flag length (bars)
    breakout_flag_max_days: int = 20     # maximum flag length (bars)
    breakout_prior_move_min_pct: float = 30.0  # pole: minimum prior advance %
    pole_min_bars: int = 3               # shortest valid pole (bars)
    pole_max_bars: int = 60              # search back this far for pole start
    min_adr_pct: float = 5.0            # ADR hard floor for breakout candidates


@dataclass
class EpResult:
    ticker: str
    price: float
    gap_pct: float
    gap_type: str          # "open_gap" or "high_gap"
    vol_ratio: float
    dollar_vol: float
    base_range_pct: float
    adr_pct: float
    stop: float
    target: float
    stop_distance_pct: float
    score: int
    entry_price: float = 0.0
    notes: str = ""


@dataclass
class ParabolicResult:
    ticker: str
    price: float
    climax_peak: float       # price at the climax top
    climax_gain_pct: float   # % gain during the climax run
    rollover_pct: float      # % decline from climax peak to current
    adr_pct: float
    rel_vol: float
    dollar_vol: float
    stop: float              # stop for the short (above EMA9 or recent bounce)
    target: float
    stop_distance_pct: float
    score: int
    notes: str = ""


@dataclass
class BreakoutResult:
    ticker: str
    price: float
    prior_move_pct: float
    prior_move_days: int
    consolidation_days: int
    consolidation_range_pct: float
    vol_dryup_ratio: float       # avg consol vol / 50d avg vol
    dollar_vol: float
    ema10: float
    ema20: float
    dist_to_ema10_pct: float
    dist_to_52w_high_pct: float
    stop: float
    target: float
    stop_distance_pct: float
    score: int
    notes: str = ""


def scan_ep(
    universe: dict[str, DailyBars],
    cfg: QullConfig | None = None,
) -> list[EpResult]:
    """Run Qullamaggie EP scanner."""
    if cfg is None:
        cfg = QullConfig()

    results: list[EpResult] = []

    for sym, data in universe.items():
        bars = data.bars
        n = len(bars)
        if n < 150:
            continue

        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        lows = [b.low for b in bars]
        opens = [b.open for b in bars]
        vols = [b.volume for b in bars]

        price = closes[-1]
        if price < cfg.min_price:
            continue
        
        dv = dollar_volume(bars)
        if dv < cfg.min_dollar_vol:
            continue
        
        # 52-week high gate (distance must be <= 10%)
        high_52w = max(highs[-252:]) if n >= 252 else max(highs)
        dist_52w = (high_52w - price) / price * 100
        if dist_52w > 10.0:
            continue

        prev_close = closes[-2]
        latest_open = opens[-1]
        latest_high = highs[-1]

        # Gap detection (two methods)
        open_gap = (latest_open - prev_close) / prev_close * 100
        high_gap = (latest_high - prev_close) / prev_close * 100

        if open_gap < cfg.ep_gap_threshold and high_gap < cfg.ep_gap_threshold:
            continue

        # Pick the better gap
        if open_gap >= cfg.ep_gap_threshold and open_gap >= high_gap:
            gap_pct = open_gap
            gap_type = "open_gap"
        else:
            gap_pct = high_gap
            gap_type = "high_gap"

        # Volume surge
        avg_vol = avg_volume(bars)
        latest_vol = vols[-1]
        vol_ratio = latest_vol / avg_vol if avg_vol > 0 else 0.0
        if vol_ratio < cfg.ep_vol_surge_min:
            continue

        # Base consolidation (look back up to 125 days before the gap)
        lookback = min(125, n - 5)
        base = bars[-lookback:-2]  # exclude last 2 bars
        if len(base) < 20:
            continue
        base_high = max(b.high for b in base)
        base_low = min(b.low for b in base)
        base_range = (base_high - base_low) / base_low * 100
        if base_range > cfg.ep_base_max_range:
            continue

        # Stop and target
        stop = min(lows[-1], lows[-2])
        if stop == price:
            stop = lows[-2]
        stop_dist = (price - stop) / price * 100
        target = price + 2 * (price - stop)

        # Score — bonus for larger gaps (EP is a momentum trade)
        adr = adr_pct(bars)
        dv = dollar_volume(bars)
        score = min(100, int(
            gap_pct * 3 +
            adr * 5 +
            max(0, 50 - base_range) * 0.5 +
            (10 if gap_type == "open_gap" else 0) +
            (10 if gap_pct >= 10 else 0)
        ))

        notes = f"{gap_type} gap+{gap_pct:.1f}% vol{vol_ratio:.1f}x base{base_range:.0f}%"

        # Buy Zone Gate: Reject if too extended from trigger (pivot)
        if (price - stop) / stop * 100 > cfg.max_pivot_extension:
            continue

        results.append(EpResult(
            ticker=sym, price=price, gap_pct=gap_pct, gap_type=gap_type,
            vol_ratio=vol_ratio, dollar_vol=dv, base_range_pct=base_range, adr_pct=adr,
            stop=stop, target=target, stop_distance_pct=stop_dist,
            entry_price=price,
            score=score, notes=notes,
        ))

    results.sort(key=lambda r: -r.score)
    return results


def scan_parabolic(
    universe: dict[str, DailyBars],
    cfg: QullConfig | None = None,
) -> list[ParabolicResult]:
    """Qullamaggie Parabolic SHORT scanner.

    Finds stocks that made a vertical climax run (≥50% in ≤20 bars)
    and have since rolled over ≥25% from the peak. This is the Qullamaggie
    short setup: the climax run exhausts buyers, stock fails and rolls over,
    short into dead-cat bounces below EMA9/EMA21 resistance.
    """
    if cfg is None:
        cfg = QullConfig()

    results: list[ParabolicResult] = []

    for sym, data in universe.items():
        bars = data.bars
        n = len(bars)
        if n < 80:
            continue

        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        vols = [b.volume for b in bars]

        price = closes[-1]

        # ── Step 1: Find prior climax run ────────────────────────────────────
        # Search last 60–120 bars (not the most recent 5) for a ≥50% gain
        # in ≤20 bars — this is the vertical parabolic advance.
        search_end = n - 5           # don't use last 5 bars as peak
        search_start = max(0, n - 120)

        climax_found = False
        climax_peak = 0.0
        climax_gain = 0.0

        for peak_idx in range(search_end, search_start, -1):
            peak_close = closes[peak_idx]
            for lookback in range(3, 21):
                base_idx = peak_idx - lookback
                if base_idx < 0:
                    break
                base_close = closes[base_idx]
                if base_close <= 0:
                    continue
                gain = (peak_close - base_close) / base_close * 100
                if gain >= cfg.para_climax_min_gain:
                    climax_found = True
                    climax_peak = peak_close
                    climax_gain = gain
                    break
            if climax_found:
                break

        if not climax_found or climax_peak <= 0:
            continue

        # ── Step 2: Rollover confirmed ───────────────────────────────────────
        rollover = (climax_peak - price) / climax_peak * 100
        if rollover < cfg.para_rollover_min:
            continue

        # ── Step 3: Short entry — price below key EMAs ───────────────────────
        ema9_vals = ema(closes, 9)
        ema21_vals = ema(closes, 21)
        ema9 = ema9_vals[-1]
        ema21 = ema21_vals[-1]

        # Must be below both EMA9 and EMA21 (structural breakdown)
        if price >= ema9 or price >= ema21:
            continue

        # ── Stop and target ──────────────────────────────────────────────────
        # Stop: just above EMA9 or recent 5-bar high (whichever is lower)
        recent_high_5 = max(highs[-5:])
        stop_price = min(ema9, recent_high_5) * 1.01  # 1% above the reference
        stop_dist = (stop_price - price) / price * 100 if price > 0 else 0.0
        target = price - 2 * (stop_price - price)  # 2:1 below

        # Dead-cat bounce context
        recent_low = min(closes[-10:])
        bounce_from_low = (price - recent_low) / recent_low * 100 if recent_low > 0 else 0.0

        adr = adr_pct(bars)
        dv = dollar_volume(bars)
        avg_vol = avg_volume(bars)
        rel_vol = vols[-1] / avg_vol if avg_vol > 0 else 0.0

        score = min(100, int(
            rollover * 0.4 +
            climax_gain * 0.2 +
            adr * 2 +
            (10 if bounce_from_low >= 5 else 0) +
            (10 if rel_vol >= 1.5 else 0)
        ))

        notes = (
            f"climax+{climax_gain:.0f}% peak${climax_peak:.2f} "
            f"dd{rollover:.0f}% bounce{bounce_from_low:.0f}% "
            f"stop>${stop_price:.2f}"
        )

        results.append(ParabolicResult(
            ticker=sym,
            price=price,
            climax_peak=climax_peak,
            climax_gain_pct=climax_gain,
            rollover_pct=rollover,
            adr_pct=adr,
            rel_vol=rel_vol,
            dollar_vol=dv,
            stop=stop_price,
            target=target,
            stop_distance_pct=stop_dist,
            score=score,
            notes=notes,
        ))

    results.sort(key=lambda r: -r.score)
    return results


# ── Breakout / Flag ──

def scan_breakout(
    universe: dict[str, DailyBars],
    cfg: QullConfig | None = None,
) -> list[BreakoutResult]:
    """Qullamaggie Breakout/Flag scanner.

    Correct pole/flag separation: flag = most recent N bars, pole is searched
    BEFORE the flag starts. The pole and flag windows are fully independent.

    Criteria:
    - Flag: 5–20 bar tight consolidation (most recent bars)
    - Pole: 30%+ advance in 3–60 bars, ending just before the flag
    - Volume dry-up during flag vs 50-day average
    - ADR ≥ 5% (Qullamaggie hard floor)
    - Price near EMA10/EMA20
    - Near 52-week high
    """
    if cfg is None:
        cfg = QullConfig()

    results: list[BreakoutResult] = []

    for sym, data in universe.items():
        bars = data.bars
        n = len(bars)
        if n < 150:
            continue

        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        lows = [b.low for b in bars]
        vols = [b.volume for b in bars]

        price = closes[-1]

        # ADR gate first (cheap filter)
        adr_val = adr_pct(bars)
        if adr_val < cfg.min_adr_pct:
            continue

        # 52-week high gate (EP specific)
        high_52w = max(closes[-252:]) if n >= 252 else max(closes)
        dist_52w = (high_52w - price) / high_52w * 100
        if dist_52w > 10.0:
            continue

        # Dollar-volume gate (EP specific)
        dv = dollar_volume(bars)
        if dv < cfg.min_dollar_vol:
            continue

        # 50-day average volume (reference for dry-up check)
        vol_50d = avg_volume(bars, 50)

        best: BreakoutResult | None = None

        # Try each flag length — prefer shorter (better quality)
        for flag_len in range(cfg.breakout_flag_min_days, cfg.breakout_flag_max_days + 1):
            if n < flag_len + cfg.pole_min_bars + 5:
                continue

            # ── Flag quality ──────────────────────────────────────────────
            consol_bars = bars[-flag_len:]
            consol_high = max(b.high for b in consol_bars)
            consol_low = min(b.low for b in consol_bars)
            consol_range = (consol_high - consol_low) / consol_low * 100

            # Tight range: allow wider for high-ADR stocks
            adr_limit = 15.0 if adr_val >= 7.0 else 12.0
            if consol_range > adr_limit:
                continue

            # Volume dry-up: avg consol volume vs 50-day average
            vol_consol = sum(b.volume for b in consol_bars) / len(consol_bars)
            dryup = vol_consol / vol_50d if vol_50d > 0 else 1.0
            if dryup > 1.3:
                continue

            # ── Pole search ───────────────────────────────────────────────
            # Pole ends at the bar just before the flag starts
            flag_start_idx = n - flag_len  # first bar of flag
            pole_end_close = closes[flag_start_idx - 1]

            pole_found = False
            pole_move = 0.0
            pole_days = 0

            for pole_len in range(cfg.pole_min_bars, cfg.pole_max_bars + 1):
                pole_start_idx = flag_start_idx - 1 - pole_len
                if pole_start_idx < 0:
                    break
                pole_start_close = closes[pole_start_idx]
                if pole_start_close <= 0:
                    continue
                move = (pole_end_close - pole_start_close) / pole_start_close * 100
                if move >= cfg.breakout_prior_move_min_pct:
                    pole_move = move
                    pole_days = pole_len
                    pole_found = True
                    break

            if not pole_found:
                continue

            # ── EMA proximity ─────────────────────────────────────────────
            ema10_vals = ema(closes, 10)
            ema20_vals = ema(closes, 20)
            ema10 = ema10_vals[-1]
            ema20 = ema20_vals[-1]

            dist_to_ema10 = (price - ema10) / ema10 * 100
            dist_to_ema20 = (price - ema20) / ema20 * 100

            if not (-7.0 <= dist_to_ema20 <= 7.0):
                continue
            if dist_to_ema10 > 8.0:
                continue

            # ── Stop and target ───────────────────────────────────────────
            stop = consol_low
            stop_dist = (price - stop) / price * 100
            target = price + 2 * (price - stop)
            dv = dollar_volume(bars)

            # Score
            score = 0
            score += min(40, int(pole_move * 0.5))     # bigger pole = more credit
            score += 20 if consol_range <= 6 else 10
            score += 15 if dryup <= 0.7 else 8 if dryup <= 1.0 else 0
            score += 10 if -3.0 <= dist_to_ema10 <= 5.0 else 0
            score += 10 if dist_52w <= 10 else 5 if dist_52w <= 20 else 0
            score += 10 if stop_dist <= 6 else 5 if stop_dist <= 10 else 0
            score += 5 if flag_len <= 12 else 0   # tighter flag = bonus
            score = min(100, score)

            notes = (
                f"pole+{pole_move:.0f}%/{pole_days}d "
                f"flag{flag_len}d rng{consol_range:.1f}% "
                f"dry{dryup:.2f}x"
            )

            candidate = BreakoutResult(
                ticker=sym, price=price,
                prior_move_pct=pole_move, prior_move_days=pole_days,
                consolidation_days=flag_len,
                consolidation_range_pct=consol_range,
                vol_dryup_ratio=dryup,
                dollar_vol=dv,
                ema10=ema10, ema20=ema20,
                dist_to_ema10_pct=dist_to_ema10,
                dist_to_52w_high_pct=dist_52w,
                stop=stop, target=target, stop_distance_pct=stop_dist,
                score=score, notes=notes,
            )

            # Keep best-scoring result if multiple flag lengths qualify
            if best is None or score > best.score:
                best = candidate

        if best:
            results.append(best)

    results.sort(key=lambda r: -r.score)
    return results


# ── Formatting (Breakout/Flag) ──

def format_breakout_txt(results: list[BreakoutResult], limit: int = 20) -> str:
    lines = []
    lines.append("QULLAMAGGIE — BREAKOUT / FLAG")
    lines.append("=" * 120)
    lines.append(f"Total Breakout candidates: {len(results)}  |  Showing top {limit}")
    lines.append(f"{'#':>4} {'Ticker':<8} {'Price':>8} {'Pole%':>6} {'PDays':>5} "
                 f"{'FlagD':>5} {'Rng%':>5} {'Dry':>5} {'EMA10':>8} {'Dist%':>6} "
                 f"{'Stop':>8} {'Tgt':>8} {'Score':>5} Notes")
    lines.append("-" * 120)
    for i, r in enumerate(results[:limit], 1):
        lines.append(
            f"{i:>4} {r.ticker:<8} {r.price:>8.2f} {r.prior_move_pct:>6.1f} {r.prior_move_days:>5} "
            f"{r.consolidation_days:>5} {r.consolidation_range_pct:>5.1f} {r.vol_dryup_ratio:>5.2f} "
            f"{r.ema10:>8.2f} {r.dist_to_ema10_pct:>6.1f} "
            f"{r.stop:>8.2f} {r.target:>8.2f} {r.score:>5} {r.notes}"
        )
    return "\n".join(lines)


def format_breakout_csv(results: list[BreakoutResult]) -> str:
    lines = [
        "ticker,price,prior_move_pct,prior_move_days,consolidation_days,"
        "consolidation_range_pct,vol_dryup_ratio,dollar_vol_20d,ema10,ema20,dist_to_ema10_pct,"
        "dist_to_52w_high_pct,stop,target,stop_distance_pct,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.prior_move_pct:.2f},{r.prior_move_days},"
            f"{r.consolidation_days},{r.consolidation_range_pct:.2f},{r.vol_dryup_ratio:.2f},"
            f"{r.dollar_vol:.0f},"
            f"{r.ema10:.2f},{r.ema20:.2f},{r.dist_to_ema10_pct:.2f},"
            f"{r.dist_to_52w_high_pct:.2f},{r.stop:.2f},{r.target:.2f},"
            f"{r.stop_distance_pct:.2f},{r.score},{r.notes}"
        )
    return "\n".join(lines)


# ── Formatting (EP) ──

def format_ep_txt(results: list[EpResult], limit: int = 20) -> str:
    lines = []
    lines.append("QULL EP")
    lines.append("=" * 70)
    lines.append(f"{len(results)} candidates")
    lines.append(f"{'#':<9} {'Price':>6} {'Gap%':>5} {'Type':6} {'Vol/x':>5} {'ADR%':>5} {'Stop':>6} {'Target':>7} {'Score':>3}")
    lines.append("-" * 60)
    for i, r in enumerate(results[:limit], 1):
        gap_type = "gap" if r.gap_type == "open_gap" else "HL"
        lines.append(
            f"{i:>2} {r.ticker:<9} {r.price:>6.2f} {r.gap_pct:>5.1f} {gap_type:<6} "
            f"{r.vol_ratio:>5.1f} {r.adr_pct:>5.1f} {r.stop:>6.2f} {r.target:>7.2f} {r.score:>3}"
        )
    return "\n".join(lines)


def format_ep_csv(results: list[EpResult]) -> str:
    lines = [
        "ticker,price,gap_pct,gap_type,vol_ratio,dollar_vol_20d,base_range_pct,"
        "adr_pct,stop,target,stop_distance_pct,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.gap_pct:.2f},{r.gap_type},{r.vol_ratio:.2f},"
            f"{r.dollar_vol:.0f},{r.base_range_pct:.2f},{r.adr_pct:.2f},{r.stop:.2f},{r.target:.2f},"
            f"{r.stop_distance_pct:.2f},{r.score},{r.notes}"
        )
    return "\n".join(lines)


# ── Formatting (Parabolic Short) ──

def format_para_txt(results: list[ParabolicResult], limit: int = 20) -> str:
    lines = []
    lines.append("QULL PARABOLIC SHORT")
    lines.append("=" * 80)
    lines.append(f"{len(results)} candidates")
    lines.append(
        f"{'#':<9} {'Price':>6} {'Peak$':>7} {'Climax%':>7} {'DD%':>6} "
        f"{'ADR%':>5} {'RVol':>5} {'Stop$':>7} {'Target':>7} {'Score':>3}"
    )
    lines.append("-" * 70)
    for i, r in enumerate(results[:limit], 1):
        lines.append(
            f"{i:>2} {r.ticker:<9} {r.price:>6.2f} {r.climax_peak:>7.2f} "
            f"{r.climax_gain_pct:>7.0f} {r.rollover_pct:>6.0f} "
            f"{r.adr_pct:>5.1f} {r.rel_vol:>5.2f} "
            f"{r.stop:>7.2f} {r.target:>7.2f} {r.score:>3}"
        )
    if results:
        lines.append("")
        lines.append("SHORT setup: entry at current price, stop above EMA9/recent bounce, target 2:1 below.")
    return "\n".join(lines)


def format_para_csv(results: list[ParabolicResult]) -> str:
    lines = [
        "ticker,price,climax_peak,climax_gain_pct,rollover_pct,adr_pct,"
        "rel_vol,dollar_vol_20d,stop,target,stop_distance_pct,score,notes"
    ]
    for r in results:
        lines.append(
            f"{r.ticker},{r.price:.2f},{r.climax_peak:.2f},{r.climax_gain_pct:.2f},"
            f"{r.rollover_pct:.2f},{r.adr_pct:.2f},"
            f"{r.rel_vol:.2f},{r.dollar_vol:.0f},{r.stop:.2f},{r.target:.2f},"
            f"{r.stop_distance_pct:.2f},{r.score},{r.notes}"
        )
    return "\n".join(lines)
