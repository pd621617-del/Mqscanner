"""Read SQLite cache directly, return DailyBars models.

No yfinance calls. Never fetches live data.
Validates bars: recency, count, sort order.
"""
from __future__ import annotations
import json
import sqlite3
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from models import DailyBar, DailyBars

CACHE_DIR = Path(__file__).parent / "cache"
DB_PATH = CACHE_DIR / "market_data.db"


def _connect() -> sqlite3.Connection:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(DB_PATH))


def load_all_bars(
    provider: str = "yf_daily",
    interval: str = "2y",
    min_bars: int = 200,
    max_days_stale: int = 3,
) -> dict[str, DailyBars]:
    """Return all cached symbols with valid, recent OHLCV bars.

    Args:
        provider: Cache provider key (e.g. 'yf_daily').
        interval: Cache interval key (e.g. '2y').
        min_bars: Minimum number of daily bars required per symbol.
        max_days_stale: Maximum days since last bar date to consider valid.

    Returns:
        Dict of symbol -> DailyBars, only symbols passing validation.
    """
    conn = _connect()
    now = datetime.now(timezone.utc)
    rows = conn.execute(
        """SELECT symbol, data FROM cache
           WHERE provider=? AND interval=?""",
        (provider, interval),
    ).fetchall()
    conn.close()

    today = date.today()
    result: dict[str, DailyBars] = {}
    skipped: list[tuple[str, str]] = []

    for sym, data_json in rows:
        try:
            raw = json.loads(data_json)
            bar_dicts = raw.get("bars", [])
            if not isinstance(bar_dicts, list) or len(bar_dicts) < min_bars:
                skipped.append((sym, f"bars={len(bar_dicts)} < {min_bars}"))
                continue

            # Parse into DailyBar list
            bars: list[DailyBar] = []
            ok = True
            for b in bar_dicts:
                try:
                    bar = DailyBar(
                        date=date.fromisoformat(b["date"]),
                        open=float(b["open"]),
                        high=float(b["high"]),
                        low=float(b["low"]),
                        close=float(b["close"]),
                        volume=int(b["volume"]),
                    )
                    bars.append(bar)
                except (KeyError, ValueError, TypeError) as e:
                    skipped.append((sym, f"bad bar: {e}"))
                    ok = False
                    break
            if not ok:
                continue

            # Validate sort order (ascending date)
            for i in range(1, len(bars)):
                if bars[i].date < bars[i - 1].date:
                    skipped.append((sym, "bars not sorted ascending"))
                    ok = False
                    break
            if not ok:
                continue

            # Check recency
            last_date = bars[-1].date
            days_since = (today - last_date).days
            if days_since > max_days_stale:
                skipped.append((sym, f"last bar {last_date} ({days_since}d stale)"))
                continue

            # Basic OHLCV sanity
            for b in bars:
                if b.high < b.low or b.close <= 0 or b.volume < 0:
                    skipped.append((sym, f"invalid OHLCV on {b.date}"))
                    ok = False
                    break
            if not ok:
                continue

            result[sym] = DailyBars(symbol=sym, bars=bars, provider=provider)

        except (json.JSONDecodeError, ValueError, TypeError) as e:
            skipped.append((sym, f"parse error: {e}"))

    if skipped:
        for sym, reason in skipped:
            pass  # callers can inspect logging if they want
    return result


def count_cached_symbols(provider: str = "yf_daily", interval: str = "2y") -> int:
    """Quick count of cached symbols without loading full data."""
    conn = _connect()
    count = conn.execute(
        "SELECT COUNT(*) FROM cache WHERE provider=? AND interval=?",
        (provider, interval),
    ).fetchone()[0]
    conn.close()
    return count


def load_fundamentals_metadata(provider: str = "yf_fund", interval: str = "quarter") -> dict[str, dict]:
    """Return cached fundamentals metadata by symbol.

    This is read-only and never fetches live data. Missing metadata is fine;
    UniverseFilter applies metadata gates only when fields are present.
    """
    conn = _connect()
    try:
        rows = conn.execute(
            """SELECT symbol, data FROM cache
               WHERE provider=? AND interval=?""",
            (provider, interval),
        ).fetchall()
    finally:
        conn.close()

    result: dict[str, dict] = {}
    for sym, data_json in rows:
        try:
            raw = json.loads(data_json)
            if isinstance(raw, dict):
                result[str(sym).upper()] = raw
        except (json.JSONDecodeError, TypeError):
            continue
    return result
