#!/usr/bin/env python3

"""refresh.py — Refresh SQLite cache from yfinance with rate limits.

Usage:
    python3 refresh.py                    # refresh all stale/missing symbols
    python3 refresh.py --force            # force refresh all cached symbols
    python3 refresh.py --symbols AAPL,MSFT  # refresh specific symbols only
    python3 refresh.py --end-date 20260603  # refresh up to specific date (inclusive)

Rate limits:
    - Batch size: 10 symbols per yfinance call
    - Sleep: 3 seconds between batches
    - Logs failures but continues
"""
from __future__ import annotations
import argparse
import json
import logging
import sqlite3
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

import yfinance as yf
import pandas as pd
import math

PROJECT = Path(__file__).parent
CACHE_DIR = PROJECT / "cache"
DB_PATH = CACHE_DIR / "market_data.db"

BATCH_SIZE = 10
SLEEP_BETWEEN = 3
YF_PERIOD = "2y"
YF_INTERVAL = "1d"
YF_TTL_HOURS = 16

# Custom start/end for date-specific refresh
_custom_start: str | None = None
_custom_end: str | None = None


def get_db() -> sqlite3.Connection:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(DB_PATH))


def get_stale_symbols(force: bool = False) -> list[str]:
    """Return symbols whose cache is expired or missing."""
    conn = get_db()
    now = datetime.now(timezone.utc).isoformat()

    _BENCHMARKS = {"SPY", "QQQ"}
    if force:
        rows = conn.execute(
            "SELECT DISTINCT symbol FROM cache WHERE provider=? AND interval=?",
            ("yf_daily", YF_PERIOD),
        ).fetchall()
        symbols = list(set(r[0] for r in rows) | _BENCHMARKS)
    else:
        # Expired or all missing — get from prescreen file or cache keys
        rows = conn.execute(
            "SELECT DISTINCT symbol FROM cache WHERE provider=? AND interval=?",
            ("yf_daily", YF_PERIOD),
        ).fetchall()
        all_cached = [r[0] for r in rows]

        # Check which are expired
        expired = conn.execute(
            "SELECT symbol FROM cache WHERE provider=? AND interval=? AND expires_at <= ?",
            ("yf_daily", YF_PERIOD, now),
        ).fetchall()
        expired_syms = set(r[0] for r in expired)

        # Also check prescreen file
        prescreen_path = PROJECT / "data" / "us_universe_prescreened.txt"
        prescreen_syms: set[str] = set()
        if prescreen_path.exists():
            prescreen_syms = set(
                l.strip() for l in prescreen_path.read_text().splitlines() if l.strip()
            )

        # Symbols to refresh: expired cached + prescreen symbols not in cache
        # Always include benchmark tickers (regime detection needs SPY)
        symbols = list(expired_syms | (prescreen_syms - set(all_cached)) | (_BENCHMARKS - set(all_cached)))

    conn.close()
    return symbols


def set_cached(symbol: str, bars: list[dict], conn: sqlite3.Connection):
    """Store bars in cache with TTL."""
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=YF_TTL_HOURS)
    data = json.dumps({
        "symbol": symbol,
        "bars": bars,
        "provider": "yfinance",
        "fetched_at": now.isoformat(),
    })
    conn.execute(
        """INSERT OR REPLACE INTO cache (provider, symbol, interval, data, as_of, expires_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("yf_daily", symbol, YF_PERIOD, data, now.isoformat(), expires.isoformat()),
    )
    conn.commit()


def fetch_batch(symbols: list[str]) -> list[tuple[str, list[dict] | None, str | None]]:
    """Fetch a batch of symbols from yfinance.

    Returns list of (symbol, bars_or_None, error_or_None).
    """
    if not symbols:
        return []

    try:
        if _custom_start is not None and _custom_end is not None:
            df = yf.download(symbols, start=_custom_start, end=_custom_end,
                             interval=YF_INTERVAL, progress=False, group_by="ticker")
        else:
            df = yf.download(symbols, period=YF_PERIOD, interval=YF_INTERVAL,
                             progress=False, group_by="ticker")
    except Exception as e:
        return [(s, None, str(e)) for s in symbols]

    results: list[tuple[str, list[dict] | None, str | None]] = []

    for sym in symbols:
        try:
            # yfinance returns different shapes depending on single vs multi
            if len(symbols) == 1:
                # Newer yfinance may return MultiIndex even for single symbol; flatten it
                ticker_df = df
                if isinstance(ticker_df.columns, pd.MultiIndex):
                    ticker_df = ticker_df.droplevel(1, axis=1) if sym in ticker_df.columns.get_level_values(1) \
                        else ticker_df.droplevel(0, axis=1)
            else:
                # With group_by="ticker", level 0 = ticker, level 1 = OHLCV field
                # Check if sym exists in level 0
                if df.columns.nlevels > 1 and sym in df.columns.get_level_values(0):
                    ticker_df = df[sym]
                elif df.columns.nlevels > 1 and sym in df.columns.get_level_values(1):
                    ticker_df = df.xs(sym, axis=1, level=1)
                else:
                    ticker_df = None

            if ticker_df is None or ticker_df.empty:
                results.append((sym, None, "no data"))
                continue

            bars: list[dict] = []
            for idx, row in ticker_df.iterrows():
                try:
                    open_ = float(row["Open"])
                    high = float(row["High"])
                    low = float(row["Low"])
                    close = float(row["Close"])
                    volume = row["Volume"]
                    # Check for NaN (or None) in any field
                    if pd.isna(open_) or pd.isna(high) or pd.isna(low) or pd.isna(close) or pd.isna(volume):
                        # Skip this row
                        continue
                    bars.append({
                        "date": idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx.date()),
                        "open": open_,
                        "high": high,
                        "low": low,
                        "close": close,
                        "volume": int(volume),
                    })
                except (ValueError, TypeError, KeyError) as e:
                    results.append((sym, None, f"bad row {idx}: {e}"))
                    break
            else:
                results.append((sym, bars, None))
        except Exception as e:
            results.append((sym, None, str(e)))

    return results


def main():
    global _custom_start, _custom_end
    parser = argparse.ArgumentParser(description="Refresh SQLite cache from yfinance")
    parser.add_argument("--force", action="store_true", help="Force refresh all cached symbols")
    parser.add_argument("--symbols", type=str, default=None, help="Comma-separated symbols to refresh")
    parser.add_argument("--end-date", type=str, default=None, help="End date for data in YYYYMMDD format")
    args = parser.parse_args()

    # Adjust for end-date
    if args.end_date:
        try:
            end_dt = datetime.strptime(args.end_date, "%Y%m%d")
            # Approximate 2 years of data before end date
            start_dt = end_dt - timedelta(days=365*2)
            _custom_start = start_dt.strftime("%Y-%m-%d")
            _custom_end = end_dt.strftime("%Y-%m-%d")
            logger.info(f"Using custom date range: {_custom_start} to {_custom_end}")
        except ValueError:
            logger.error(f"Invalid end-date format: {args.end_date}. Use YYYYMMDD.")
            sys.exit(1)

    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
        logger.info(f"Refreshing {len(symbols)} specified symbols")
    else:
        symbols = get_stale_symbols(force=args.force)
        logger.info(f"Found {len(symbols)} stale/missing symbols to refresh")

    if not symbols:
        logger.info("Nothing to refresh.")
        return

    conn = get_db()
    total = len(symbols)
    succeeded = 0
    failed = 0
    t_start = time.time()

    for i in range(0, total, BATCH_SIZE):
        batch = symbols[i:i + BATCH_SIZE]
        logger.info(f"  batch {i//BATCH_SIZE + 1}/{(total + BATCH_SIZE - 1)//BATCH_SIZE}  ({i+1}-{min(i+BATCH_SIZE, total)}/{total})")

        results = fetch_batch(batch)

        for sym, bars, err in results:
            if bars and len(bars) > 50:
                set_cached(sym, bars, conn)
                succeeded += 1
            else:
                reason = err or f"bars={len(bars) if bars else 0}"
                logger.warning(f"  SKIP {sym}: {reason}")
                failed += 1

        if i + BATCH_SIZE < total:
            time.sleep(SLEEP_BETWEEN)

    conn.close()
    elapsed = time.time() - t_start
    logger.info(f"\nDone in {elapsed:.0f}s. Succeeded: {succeeded}, Failed: {failed}")


if __name__ == "__main__":
    main()