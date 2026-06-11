"""RS ranking — percentile ranking of symbols across the active universe."""

from typing import Optional
from models import DailyBar, DailyBars


def compute_performance_pct(bars: list[DailyBar], days: int) -> Optional[float]:
    """Compute percentage return over N trading days."""
    if len(bars) <= days or days <= 0:
        return None
    start_price = bars[-days - 1].close
    end_price = bars[-1].close
    if start_price <= 0:
        return None
    return round((end_price / start_price - 1) * 100, 2)


def rs_percentile(symbol_perf: dict[str, dict[str, float]],
                  metric: str = "rs_composite") -> dict[str, int]:
    """Rank all symbols by a performance metric and assign percentile ranks.

    Args:
        symbol_perf: {symbol: {"rs_3m": ..., "rs_6m": ..., "rs_12m": ..., "rs_composite": ...}}
        metric: which key to rank by

    Returns:
        {symbol: percentile_rank} where 99 = best, 0 = worst
    """
    scored = []
    for sym, perfs in symbol_perf.items():
        val = perfs.get(metric)
        if val is not None:
            scored.append((sym, val))

    scored.sort(key=lambda x: x[1], reverse=True)
    n = len(scored)
    if n == 0:
        return {}

    ranks = {}
    for i, (sym, _) in enumerate(scored):
        ranks[sym] = round((1 - i / n) * 100)

    return ranks


def build_rs_rankings(bars_data: dict[str, DailyBars],
                      spy_bars: Optional[DailyBars] = None) -> dict[str, dict]:
    """Build RS rankings across the full universe.

    Returns {symbol: {"rs_3m": ..., "rs_6m": ..., "rs_12m": ..., "rs_composite": ..., "rs_rank": ...}}
    """
    symbol_perf: dict[str, dict[str, float]] = {}
    periods = {"rs_3m": 63, "rs_6m": 126, "rs_12m": 252}

    for sym, daily_bars in bars_data.items():
        bars = daily_bars.bars
        perfs = {}
        for key, days in periods.items():
            sym_ret = compute_performance_pct(bars, days)
            if sym_ret is None:
                continue

            # Subtract SPY return if available
            if spy_bars and len(spy_bars.bars) > days:
                spy_ret = compute_performance_pct(spy_bars.bars, days)
                if spy_ret is not None:
                    perfs[key] = sym_ret - spy_ret
                else:
                    perfs[key] = sym_ret
            else:
                perfs[key] = sym_ret

        if perfs:
            # Composite: equal weight of available periods
            composite = sum(perfs.values()) / len(perfs)
            perfs["rs_composite"] = round(composite, 2)
            symbol_perf[sym] = perfs

    # Rank by composite
    ranks = rs_percentile(symbol_perf, "rs_composite")

    # Merge
    results = {}
    for sym in bars_data:
        perfs = symbol_perf.get(sym, {})
        results[sym] = {
            "rs_3m": perfs.get("rs_3m"),
            "rs_6m": perfs.get("rs_6m"),
            "rs_12m": perfs.get("rs_12m"),
            "rs_composite": perfs.get("rs_composite"),
            "rs_rank": ranks.get(sym, 0),
        }

    return results


def compute_leader_percentile(bars_data: dict[str, DailyBars]) -> dict[str, float]:
    """Compute leader percentile — top performers by 1/3/6 month returns.

    Returns {symbol: percentile} where 0.99 = top 1%, 0.98 = top 2%, etc.
    """
    scored = []
    for sym, daily_bars in bars_data.items():
        bars = daily_bars.bars
        perf_1m = compute_performance_pct(bars, 22)
        perf_3m = compute_performance_pct(bars, 63)
        perf_6m = compute_performance_pct(bars, 126)

        if perf_1m is not None and perf_3m is not None:
            composite = (perf_1m + perf_3m + (perf_6m or 0)) / (3 if perf_6m else 2)
            scored.append((sym, composite))

    if not scored:
        return {}

    scored.sort(key=lambda x: x[1], reverse=True)
    n = len(scored)
    return {sym: round(1 - i / n, 4) for i, (sym, _) in enumerate(scored)}