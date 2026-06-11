"""SQLite cache with TTL — provider responses cached by symbol/interval/expiry."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from models import DailyBars, Fundamentals

CACHE_DIR = Path(__file__).parent / "cache"


def _get_db() -> sqlite3.Connection:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    db_path = CACHE_DIR / "market_data.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cache (
            provider TEXT NOT NULL,
            symbol TEXT NOT NULL,
            interval TEXT NOT NULL,
            data TEXT NOT NULL,
            as_of TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            PRIMARY KEY (provider, symbol, interval)
        )
    """)
    conn.commit()
    return conn


def get_cached(provider: str, symbol: str, interval: str) -> Optional[dict]:
    """Return cached data if not expired, else None."""
    conn = _get_db()
    row = conn.execute(
        "SELECT data FROM cache WHERE provider=? AND symbol=? AND interval=? AND expires_at > ?",
        (provider, symbol, interval, datetime.now(timezone.utc).isoformat()),
    ).fetchone()
    conn.close()
    if row:
        return json.loads(row[0])
    return None


def set_cached(provider: str, symbol: str, interval: str, data: dict, ttl_seconds: int):
    """Store data with TTL."""
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=ttl_seconds)
    conn = _get_db()
    conn.execute(
        """INSERT OR REPLACE INTO cache (provider, symbol, interval, data, as_of, expires_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (provider, symbol, interval, json.dumps(data, default=str), now.isoformat(), expires.isoformat()),
    )
    conn.commit()
    conn.close()


def cache_stats() -> dict:
    """Return cache hit/miss counts and size."""
    conn = _get_db()
    total = conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
    expired = conn.execute(
        "SELECT COUNT(*) FROM cache WHERE expires_at <= ?",
        (datetime.now(timezone.utc).isoformat(),),
    ).fetchone()[0]
    conn.close()
    return {"total_entries": total, "expired": expired, "active": total - expired}


def clear_expired():
    """Remove expired cache entries."""
    conn = _get_db()
    conn.execute(
        "DELETE FROM cache WHERE expires_at <= ?",
        (datetime.now(timezone.utc).isoformat(),),
    )
    conn.commit()
    conn.close()