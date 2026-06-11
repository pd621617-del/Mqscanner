#!/usr/bin/env python3
"""
Cache-only after-close scanner runner.

Scan-time rules:
- never fetch live data
- structural universe filter runs once per strategy (now strategy-specific)
- each scanner keeps its own logic and output
- standalone MACD is optional because it can promote noisy short momentum
- LLM review receives only the shortlist, not the full market
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from cache_reader import load_all_bars, load_fundamentals_metadata
from config import MIN_DOLLAR_VOL
from market_regime import detect_regime, RegimeResult

# Strategy-specific universe filters
from base_universe import BaseUniverseFilter
from pullback_universe import PullbackUniverseFilter
from qull_universe import QULLUniverseFilter
from minervini_universe import MinerviniUniverseFilter
from surf_universe import SurfUniverseFilter

from scanners import minervini as minervini_module
from scanners import momentum_macd as mm
from scanners import pullback as pb_module
from scanners import qullamaggie as qull_module
from scanners import surf as surf_module
from scanners import sma50_trend as sma50_module
from scan_history import update_history, load_new_today, load_streaks, format_persistence_badge


OUTPUT_DIR = Path("/mnt/c/Users/therock/Desktop/Scan outputs")
TODAY = date.today().strftime("%Y%m%d")


@dataclass
class ScannerBucket:
    source: str
    setup: str
    rows: list[Any]


def _record_and_badge(results: list, scanner_name: str, setup: str = "") -> dict[str, str]:
    """Update scan history and return {ticker: badge_string} for TXT output."""
    tickers = [getattr(r, "ticker", "") for r in results if getattr(r, "ticker", "")]
    if not tickers:
        return {}
    try:
        update_history(scanner_name, tickers, setup=setup)
        new_today = load_new_today(scanner_name)
        streaks = load_streaks(scanner_name)
        return {
            t: format_persistence_badge(t, streaks.get(t, 1), t in new_today)
            for t in tickers
        }
    except Exception as e:
        print(f"  [history] {scanner_name}: {e}")
        return {}

def write_txt_only(base_name: str, txt: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    txt_path = OUTPUT_DIR / f"{base_name}_{TODAY}.txt"
    txt_path.write_text(txt)
    print(f"  wrote {txt_path.name} ({len(txt.splitlines())} lines)")


def write_csv_only(base_name: str, csv: str) -> None:
    if not csv:
        return
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_DIR / f"{base_name}_{TODAY}.csv"
    csv_path.write_text(csv)
    print(f"  wrote {csv_path.name} ({len(csv.splitlines())} lines)")


def write_output(base_name: str, txt: str, csv: str = "") -> None:
    write_txt_only(base_name, txt)
    if csv:
        write_csv_only(base_name, csv)


def run_momentum(universe: dict, export_csv: bool = False) -> list[ScannerBucket]:
    print("\n-- Momentum MACD context (optional) --")
    t0 = time.time()
    signal_results, monitor_results = mm.scan(universe)
    elapsed = time.time() - t0
    print(f"  {len(universe)} symbols in {elapsed:.1f}s -> signals={len(signal_results)} monitor={len(monitor_results)}")

    if signal_results:
        write_output("momentum_macd", mm.format_txt(signal_results), mm.format_csv(signal_results) if export_csv else "")
    if monitor_results:
        write_output("momentum_macd_monitor", mm.format_monitor_txt(monitor_results), mm.format_csv(monitor_results) if export_csv else "")

    return [ScannerBucket("MomentumMACD", "signal", signal_results)]


def run_surf(universe: dict, export_csv: bool = False) -> list[ScannerBucket]:
    print("\n-- Surf EMA9/21 + pullback/confluence --")
    t0 = time.time()
    trend_results = surf_module.scan_surf(universe)
    confluence_results = surf_module.scan_confluence(universe)
    elapsed = time.time() - t0
    print(
        f"  {len(universe)} symbols in {elapsed:.1f}s -> "
        f"trend={len(trend_results)} confluence={len(confluence_results)}"
    )

    output_buckets = []
    if trend_results:
        surf_results = [r for r in trend_results if r.surf_pass]
        if surf_results:
            _record_and_badge(surf_results, "SurfEMA921", "surf_pass")
            surf_txt = surf_module.format_txt(surf_results)
            write_output("surf_ema921", surf_txt, surf_module.format_csv(surf_results) if export_csv else "")
            output_buckets.append(ScannerBucket("SurfEMA921", "surf_pass", surf_results))
    if confluence_results:
        txt = surf_module.format_confluence_txt(confluence_results)
        write_output("surf", txt, surf_module.format_confluence_csv(confluence_results) if export_csv else "")
        output_buckets.append(ScannerBucket("Surf", "MA_confluence", confluence_results))

    return output_buckets
def run_sma50_trend(universe: dict, export_csv: bool = False) -> list[ScannerBucket]:
    print("\n-- SMA50 Trend Following --")
    t0 = time.time()
    results = sma50_module.scan_sma50_trend(universe)
    elapsed = time.time() - t0
    print(f"  {len(universe)} symbols in {elapsed:.1f}s -> {len(results)} candidates")

    if results:
        _record_and_badge(results, "SMA50_Trend", "trend_pass")
        write_output("sma50_trend", sma50_module.format_txt(results), sma50_module.format_csv(results) if export_csv else "")

    return [ScannerBucket("SMA50_Trend", "trend_pass", results)]
def run_qull(universe: dict, export_csv: bool = False) -> list[ScannerBucket]:
    print("\n-- Qullamaggie EP + parabolic + breakout --")
    t0 = time.time()
    ep_results = qull_module.scan_ep(universe)
    para_results = qull_module.scan_parabolic(universe)
    breakout_results = qull_module.scan_breakout(universe)
    elapsed = time.time() - t0
    print(
        f"  {len(universe)} symbols in {elapsed:.1f}s -> "
        f"EP={len(ep_results)} parabolic={len(para_results)} breakout={len(breakout_results)}"
    )

    if ep_results or para_results or breakout_results:
        _record_and_badge(ep_results,       "QullEP",        "episodic_pivot")
        _record_and_badge(para_results,     "QullParabolic", "parabolic_short")
        _record_and_badge(breakout_results, "QullBreakout",  "breakout_flag")
        txt = "\n\n".join([
            qull_module.format_ep_txt(ep_results),
            qull_module.format_para_txt(para_results),
            qull_module.format_breakout_txt(breakout_results),
        ])
        write_txt_only("qullamaggie", txt)
        if export_csv:
            combined_csv = "\n\n".join([
                "EP\n" + qull_module.format_ep_csv(ep_results),
                "PARABOLIC\n" + qull_module.format_para_csv(para_results),
                "BREAKOUT\n" + qull_module.format_breakout_csv(breakout_results),
            ])
            write_csv_only("qullamaggie", combined_csv)

    return [
        ScannerBucket("QullEP", "episodic_pivot", ep_results),
        ScannerBucket("QullParabolic", "parabolic_short", para_results),
        ScannerBucket("QullBreakout", "breakout_flag", breakout_results),
    ]


def run_minervini(universe: dict, export_csv: bool = False, metadata: dict | None = None) -> list[ScannerBucket]:
    print("\n-- Minervini SEPA --")
    t0 = time.time()
    results = minervini_module.scan(universe, metadata=metadata or {})
    elapsed = time.time() - t0
    print(f"  {len(universe)} symbols in {elapsed:.1f}s -> {len(results)} candidates")

    if results:
        _record_and_badge(results, "Minervini", "sepa_or_technical_watch")
        write_output("sepa", minervini_module.format_txt(results), minervini_module.format_csv(results) if export_csv else "")

    return [ScannerBucket("Minervini", "sepa_or_technical_watch", results)]


def run_pullback(universe: dict, export_csv: bool = False) -> list[ScannerBucket]:
    print("\n-- Tight-Risk Pullback --")
    t0 = time.time()
    results = pb_module.scan(universe)
    elapsed = time.time() - t0
    print(f"  {len(universe)} symbols in {elapsed:.1f}s -> {len(results)} candidates")

    if results:
        _record_and_badge(results, "Pullback", "tight_risk")
        txt = "TIGHT-RISK PULLBACK\n" + "=" * 120 + "\n"
        txt += f"Total candidates: {len(results)}\n"
        txt += f"{'Ticker':<8} {'Price':>8} {'Chg%':>6} {'Setup':<20} {'Stop%':>5} {'Supp':>4} {'RVol':>5} {'ADR%':>5} {'Score':>5} Notes\n"
        txt += "-" * 120 + "\n"
        for i, r in enumerate(results[:50], 1):
            txt += (
                f"{r.ticker:<8} {r.price:>8.2f} {r.pct_change:>6.2f} {r.setup_label:<20} "
                f"{r.estimated_stop_pct:>5.1f} {r.support_cluster_count:>4} {r.rel_vol:>5.2f} "
                f"{r.adr_pct:>5.1f} {r.score:>5} {r.notes}\n"
            )
        write_output("pullback", txt)

    return [ScannerBucket("Pullback", "tight_risk", results)]


def run_overlap(buckets: list[ScannerBucket], min_sources: int = 3) -> None:
    grouped_sources: dict[str, set[str]] = defaultdict(set)
    for bucket in buckets:
        if not bucket.rows:
            continue
        for row in bucket.rows:
            ticker = getattr(row, "ticker", "")
            if ticker:
                grouped_sources[ticker].add(bucket.source)

    overlap = sorted(
        ((ticker, sorted(sources)) for ticker, sources in grouped_sources.items() if len(sources) >= min_sources),
        key=lambda item: (-len(item[1]), item[0]),
    )

    lines = [
        f"OVERLAP REPORT - symbols appearing in {min_sources}+ scanner families",
        "=" * 72,
        f"{'Ticker':<10} {'Count':>5} Sources",
        "-" * 72,
    ]
    for ticker, sources in overlap:
        lines.append(f"{ticker:<10} {len(sources):>5} {' '.join(sources)}")
    lines.append("")
    lines.append(f"Total: {len(overlap)}")

    csv_lines = ["ticker,scanner_count,sources"]
    for ticker, sources in overlap:
        csv_lines.append(f"{ticker},{len(sources)},{' '.join(sources)}")

    write_output("overlap", "\n".join(lines), "\n".join(csv_lines))


def write_llm_review_queue(buckets: list[ScannerBucket], limit: int = 150, regime: "RegimeResult | None" = None) -> None:
    rows = []
    for bucket in buckets:
        for row in bucket.rows or []:
            ticker = getattr(row, "ticker", "")
            if not ticker:
                continue
            price = _first_attr(row, "price", "close")
            score = _first_attr(row, "score", "setup_score")
            rows.append({
                "ticker": ticker,
                "source": bucket.source,
                "setup": bucket.setup,
                "price": price,
                "score": score,
                "pct_change": _first_attr(row, "pct_change"),
                "rel_vol": _first_attr(row, "rel_vol", "volume_ratio", "vol_ratio"),
                "dollar_vol": _first_attr(row, "dollar_vol"),
                "adr_pct": _first_attr(row, "adr_pct"),
                "stop_distance_pct": _first_attr(row, "stop_distance_pct"),
                "risk_flag": _first_attr(row, "risk_flag"),
                "notes": str(getattr(row, "notes", "")).replace(",", ";"),
            })

    if not rows:
        return

    rows.sort(key=lambda r: (-(r["score"] or 0), r["ticker"], r["source"]))
    rows = rows[:limit]
    headers = [
        "ticker", "source", "setup", "price", "score", "pct_change", "rel_vol",
        "dollar_vol", "adr_pct", "stop_distance_pct", "risk_flag", "notes",
    ]
    csv_lines = []
    if regime:
        csv_lines.append(f"# {regime.display_line}")
    csv_lines.append(",".join(headers))
    for row in rows:
        csv_lines.append(",".join(_csv_value(row[h]) for h in headers))
    write_csv_only("llm_review_queue", "\n".join(csv_lines))


def _first_attr(row: Any, *names: str) -> Any:
    for name in names:
        if hasattr(row, name):
            return getattr(row, name)
    return ""


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.4f}"
    text = str(value).replace('"', '""')
    if "," in text or "\n" in text:
        return f'"{text}"'
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Cache-only after-close stock scanner")
    parser.add_argument(
        "mode",
        nargs="?",
        default="all",
        choices=["all", "surf", "qull", "minervini", "momentum", "overlap", "pullback", "sma50_trend"],
        help="Scanner to run",
    )
    parser.add_argument(
        "--include-macd-standalone",
        action="store_true",
        help="Include standalone Momentum MACD in all/overlap runs.",
    )
    parser.add_argument(
        "--min-dollar-vol",
        type=float,
        default=float(MIN_DOLLAR_VOL),
        help="Global minimum 20-day average dollar volume.",
    )
    parser.add_argument(
        "--export-csv",
        action="store_true",
        help="Also write compact family CSV files. Default writes text only.",
    )
    parser.add_argument(
        "--write-diagnostics",
        action="store_true",
        help="Also write universe rejections, overlap, and LLM review queue files.",
    )
    args = parser.parse_args()

    print("Loading cache...")
    t0 = time.time()
    all_data = load_all_bars(min_bars=200, max_days_stale=3)
    elapsed = time.time() - t0
    print(f"  loaded {len(all_data)} symbols in {elapsed:.1f}s")

    # Detect regime BEFORE whitelist filter — SPY is an ETF and gets removed below
    regime = detect_regime(all_data)
    print(f"\n  {regime.display_line}\n")

    if not all_data:
        print("  ERROR: cache is empty or stale. Run refresh.py after close first.")
        sys.exit(1)

    # Filter to approved universe tickers only (blocks ETFs like SPY that slip through cache)
    universe_file = Path(__file__).parent / "data" / "us_universe_prescreened.txt"
    if universe_file.exists():
        approved = set(line.strip() for line in universe_file.read_text().splitlines() if line.strip())
        before = len(all_data)
        all_data = {s: d for s, d in all_data.items() if s.upper() in approved}
        skipped = before - len(all_data)
        if skipped:
            print(f"  universe whitelist: removed {skipped} non-approved symbols (cache had {before})")

    metadata = load_fundamentals_metadata()
    if metadata:
        print(f"  loaded cached metadata for {len(metadata)} symbols")

    # Strategy-specific universe filtering
    universes = {}

    # Pullback universe: $1 min price, $5M min dollar vol, $200B max market cap
    pullback_filter = PullbackUniverseFilter(
        metadata=metadata,
    )
    pullback_universe = pullback_filter.filter(all_data)
    universes["pullback"] = pullback_universe
    print(f"  pullback universe: {len(pullback_universe)} | rejected: {len(pullback_filter.rejections)}")
    if args.write_diagnostics:
        rejection_path = pullback_filter.write_rejections(str(OUTPUT_DIR))
        if rejection_path:
            print(f"  wrote pullback rejections: {rejection_path}")

    # QULL universe: $5 min price, $5M min dollar vol, $50B max market cap
    qull_filter = QULLUniverseFilter(
        metadata=metadata,
    )
    qull_universe = qull_filter.filter(all_data)
    universes["qull"] = qull_universe
    print(f"  qull universe: {len(qull_universe)} | rejected: {len(qull_filter.rejections)}")
    if args.write_diagnostics:
        rejection_path = qull_filter.write_rejections(str(OUTPUT_DIR))
        if rejection_path:
            print(f"  wrote qull rejections: {rejection_path}")

    # Minervini SEPA universe: $10 min price, $50M min dollar vol, $250B max market cap
    minervini_filter = MinerviniUniverseFilter(
        metadata=metadata,
    )
    minervini_universe = minervini_filter.filter(all_data)
    universes["minervini"] = minervini_universe
    print(f"  minervini universe: {len(minervini_universe)} | rejected: {len(minervini_filter.rejections)}")
    if args.write_diagnostics:
        rejection_path = minervini_filter.write_rejections(str(OUTPUT_DIR))
        if rejection_path:
            print(f"  wrote minervini rejections: {rejection_path}")

    # Surf universe: $5 min price, otherwise inherits base settings (but base already filters ETFs/ADR/etc)
    surf_filter = SurfUniverseFilter(
        metadata=metadata,
    )
    surf_universe = surf_filter.filter(all_data)
    universes["surf"] = surf_universe
    print(f"  surf universe: {len(surf_universe)} | rejected: {len(surf_filter.rejections)}")
    if args.write_diagnostics:
        rejection_path = surf_filter.write_rejections(str(OUTPUT_DIR))
        if rejection_path:
            print(f"  wrote surf rejections: {rejection_path}")

    # Momentum MACD: use traditional filtering for backward compatibility
    # But ensure it still uses base hygiene (no ETFs/ADR/etc) by using surf universe as base
    # since momentum is optional and shares similar requirements to surf
    momentum_universe = surf_universe  # Momentum MACD shares surf's universe for now
    print(f"  momentum universe: {len(momentum_universe)} symbols (shares surf universe)")

    buckets: list[ScannerBucket] = []

    run_all = args.mode in ("all", "overlap")
    include_momentum = args.mode == "momentum" or (run_all and args.include_macd_standalone)

    if include_momentum:
        buckets.extend(run_momentum(momentum_universe, export_csv=args.export_csv))

    if args.mode in ("all", "surf", "overlap"):
        buckets.extend(run_surf(surf_universe, export_csv=args.export_csv))
    if args.mode in ("all", "sma50_trend", "overlap"):
        buckets.extend(run_sma50_trend(surf_universe, export_csv=args.export_csv))

    if args.mode in ("all", "minervini", "overlap"):
        buckets.extend(run_minervini(minervini_universe, export_csv=args.export_csv, metadata=metadata))

    if args.mode in ("all", "qull", "overlap"):
        buckets.extend(run_qull(qull_universe, export_csv=args.export_csv))

    if args.mode in ("all", "pullback", "overlap"):
        buckets.extend(run_pullback(pullback_universe, export_csv=args.export_csv))

    if args.write_diagnostics and args.mode in ("all", "overlap"):
        run_overlap(buckets, min_sources=3)

    if args.write_diagnostics:
        write_llm_review_queue(buckets, regime=regime)
    total_rows = sum(len(bucket.rows or []) for bucket in buckets)
    print(f"\nDone. Total tradable symbols across all strategies. {total_rows} shortlist rows.")


if __name__ == "__main__":
    main()