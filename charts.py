#!/usr/bin/env python3
"""charts.py — Generate chart snapshots for shortlisted scanner candidates.

Usage:
    python3 charts.py                                          # all scanners, top 30 each
    python3 charts.py --momentum --top 20                       # momentum only
    python3 charts.py --symbols AAPL,MSFT --days 180            # specific symbols
    python3 charts.py --scanner surf --top 20                   # surf only

Charts include: candlesticks, volume, EMA10, EMA20, SMA50, SMA200, 20d breakout line.
"""
from __future__ import annotations
import argparse
import logging
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import mplfinance as mpf
import pandas as pd

from cache_reader import load_all_bars, DailyBar
from universe_filter import filter_universe
from scanners import momentum_macd as mm
from scanners import surf as surf_module
from scanners import qullamaggie as qull_module
from scanners import minervini as minervini_module
from indicators import ema, sma

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("/mnt/c/Users/therock/Desktop/Scan outputs/charts")
CHART_DAYS = 180  # default chart window


def get_shortlist(scanner_name: str, top_n: int = 30) -> list[str]:
    """Return shortlisted symbols from a scanner's CSV output."""
    scan_out = Path("/mnt/c/Users/therock/Desktop/Scan outputs")
    today = date.today().strftime("%Y%m%d")
    csv_file = scan_out / f"{scanner_name}_{today}.csv"
    if not csv_file.exists():
        return []

    lines = csv_file.read_text().splitlines()
    if len(lines) < 2:
        return []

    # Parse tickers from CSV, skip section headers (lines starting with == or ticker)
    tickers = []
    for line in lines:
        if not line.strip():
            continue
        if line.startswith("=") or line.startswith("ticker"):
            continue
        parts = line.split(",")
        ticker = parts[0].strip()
        # Skip non-ticker words (section labels like "=== EP ===" parsed as EP etc.)
        if ticker in ("EP", "PARABOLIC", "BREAKOUT"):
            continue
        tickers.append(ticker)
        if len(tickers) >= top_n:
            break
    return tickers


def generate_chart(symbol: str, bars: list[DailyBar], out_dir: Path, show_breakout: bool = False):
    """Generate a single candlestick chart with volume and indicators."""
    if len(bars) < 200:
        print(f"  {symbol}: not enough bars ({len(bars)}), need 200")
        return

    # Compute indicators on FULL bar history
    full_closes = [b.close for b in bars]
    full_highs = [b.high for b in bars]
    full_lows = [b.low for b in bars]
    full_volumes = [b.volume for b in bars]

    ema10_all = ema(full_closes, 10)
    ema20_all = ema(full_closes, 20)
    sma50_all = sma(full_closes, 50)
    sma200_all = sma(full_closes, 200)

    # Slice last CHART_DAYS for plotting
    plot_bars = bars[-CHART_DAYS:]
    n_plot = len(plot_bars)
    offset = len(bars) - n_plot

    dates = [b.date for b in plot_bars]
    opens = [b.open for b in plot_bars]
    highs = [b.high for b in plot_bars]
    lows = [b.low for b in plot_bars]
    closes = [b.close for b in plot_bars]
    volumes = [b.volume for b in plot_bars]

    df = pd.DataFrame({
        "Open": opens, "High": highs, "Low": lows,
        "Close": closes, "Volume": volumes,
    }, index=pd.DatetimeIndex(dates))

    # Slice indicator arrays to match chart window (already computed on full history)
    df["EMA10"] = ema10_all[-n_plot:]
    df["EMA20"] = ema20_all[-n_plot:]
    df["SMA50"] = sma50_all[-n_plot:]
    df["SMA200"] = sma200_all[-n_plot:]

    # 20-day breakout level (prior high)
    if show_breakout and len(full_closes) > 20:
        prior_20_high = max(full_closes[-21:-1])
        df["Breakout"] = [prior_20_high] * len(df)
    else:
        df["Breakout"] = [None] * len(df)

    # Plot
    apds = [
        mpf.make_addplot(df["EMA10"], color="blue", width=0.8),
        mpf.make_addplot(df["EMA20"], color="orange", width=0.8),
        mpf.make_addplot(df["SMA50"], color="green", width=0.8),
        mpf.make_addplot(df["SMA200"], color="red", width=0.8),
    ]
    if show_breakout:
        apds.append(mpf.make_addplot(df["Breakout"], color="purple", width=0.6, linestyle="dashed"))

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{symbol}.png"

    try:
        mpf.plot(
            df,
            type="candle",
            volume=True,
            addplot=apds,
            savefig=str(out_path),
            style="charles",
            title=f"{symbol}",
            figsize=(12, 8),
            tight_layout=True,
        )
        print(f"  {symbol} → {out_path.name}")
    except Exception as e:
        print(f"  {symbol}: chart error: {e}")


def generate_all(top_n: int = 30):
    """Generate charts for all scanners' shortlists."""
    out_dir = OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    # Gather all shortlisted symbols
    all_symbols: set[str] = set()
    scanner_labels: dict[str, str] = {
        "momentum_macd": "Momentum",
        "surf": "Surf",
        "surf_confluence": "SurfConfluence",
        "qullamaggie_ep": "QullEP",
        "qullamaggie_parabolic": "QullParabolic",
        "qullamaggie_breakout": "QullBreakout",
        "sepa": "SEPA",
    }
    shortlists: dict[str, list[str]] = {}

    for scanner_name, label in scanner_labels.items():
        tickers = get_shortlist(scanner_name, top_n)
        shortlists[label] = tickers
        all_symbols.update(tickers)
        print(f"  {label}: {len(tickers)} symbols shortlisted")

    # Load cache once
    print("\nLoading cache...")
    all_data = load_all_bars(min_bars=100, max_days_stale=5)
    print(f"  {len(all_data)} symbols cached")

    # Generate charts
    total = len(all_symbols)
    for i, sym in enumerate(sorted(all_symbols), 1):
        data = all_data.get(sym)
        if not data:
            print(f"  {sym}: not in cache")
            continue
        show_breakout = (
            sym in shortlists.get("Momentum", [])
            or sym in shortlists.get("QullEP", [])
            or sym in shortlists.get("QullBreakout", [])
        )
        generate_chart(sym, data.bars, out_dir, show_breakout)

    print(f"\nTotal chart symbols: {total}")
    print(f"Output: {out_dir}/")


def main():
    parser = argparse.ArgumentParser(description="Generate chart snapshots")
    parser.add_argument("--top", type=int, default=30, help="Top N symbols per scanner (default: 30)")
    parser.add_argument("--symbols", type=str, default=None, help="Comma-separated symbols")
    args = parser.parse_args()

    if args.symbols:
        # Specific symbols
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
        print(f"Generating charts for {len(symbols)} symbols...")
        all_data = load_all_bars(min_bars=100, max_days_stale=5)
        out_dir = OUTPUT_DIR
        for sym in symbols:
            data = all_data.get(sym)
            if data:
                generate_chart(sym, data.bars, out_dir, show_breakout=True)
        print(f"\nOutput: {out_dir}/")
    else:
        generate_all(top_n=args.top)


if __name__ == "__main__":
    main()
