"""
Scan history persistence for tracking ticker streaks and new appearances.
"""
import sqlite3
from pathlib import Path
from datetime import date, datetime
from typing import List, Set, Dict

DB_PATH = Path(__file__).parent / "cache" / "scan_history.db"


def _init_db():
    """Initialize the scan history database if not exists."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scan_history (
                scanner_name TEXT NOT NULL,
                ticker TEXT NOT NULL,
                first_seen DATE NOT NULL,
                last_seen DATE NOT NULL,
                streak INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (scanner_name, ticker)
            )
        """)
        conn.commit()


def update_history(scanner_name: str, tickers: List[str], setup: str = "") -> None:
    """
    Update scan history with today's results for a scanner.
    Increments streak for tickers seen yesterday, resets to 1 if missed a day,
    sets to 1 for new tickers.
    """
    _init_db()
    today = date.today()
    with sqlite3.connect(DB_PATH) as conn:
        # For each ticker, update or insert
        for ticker in tickers:
            # Get last seen and streak
            cur = conn.execute(
                "SELECT last_seen, streak FROM scan_history WHERE scanner_name=? AND ticker=?",
                (scanner_name, ticker)
            )
            row = cur.fetchone()
            if row is None:
                # New ticker
                conn.execute(
                    "INSERT INTO scan_history (scanner_name, ticker, first_seen, last_seen, streak) "
                    "VALUES (?, ?, ?, ?, 1)",
                    (scanner_name, ticker, today, today)
                )
            else:
                last_seen_str, streak = row
                last_seen = datetime.strptime(last_seen_str, "%Y-%m-%d").date()
                # Calculate days between last_seen and today
                days_diff = (today - last_seen).days
                if days_diff == 0:
                    # Already seen today (should not happen if we call once per day)
                    # Keep streak as is
                    conn.execute(
                        "UPDATE scan_history SET last_seen=? WHERE scanner_name=? AND ticker=?",
                        (today, scanner_name, ticker)
                    )
                elif days_diff == 1:
                    # Consecutive day
                    conn.execute(
                        "UPDATE scan_history SET last_seen=?, streak=streak+1 WHERE scanner_name=? AND ticker=?",
                        (today, scanner_name, ticker)
                    )
                else:
                    # Gap: reset streak to 1
                    conn.execute(
                        "UPDATE scan_history SET last_seen=?, streak=1 WHERE scanner_name=? AND ticker=?",
                        (today, scanner_name, ticker)
                    )
        conn.commit()


def load_new_today(scanner_name: str) -> Set[str]:
    """
    Return set of tickers that are appearing for the first time ever (streak=1 and first_seen=today).
    """
    _init_db()
    today = date.today()
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT ticker FROM scan_history WHERE scanner_name=? AND first_seen=? AND streak=1",
            (scanner_name, today)
        )
        return {row[0] for row in cur.fetchall()}


def load_streaks(scanner_name: str) -> Dict[str, int]:
    """
    Return dict of ticker -> current streak count for the scanner.
    """
    _init_db()
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT ticker, streak FROM scan_history WHERE scanner_name=?",
            (scanner_name,)
        )
        return {row[0]: row[1] for row in cur.fetchall()}


def format_persistence_badge(ticker: str, streak: int, is_new: bool) -> str:
    """
    Format badge for TXT output based on streak and new status.
    Returns string like '[NEW]', '[3d]', '[12d★]' etc.
    """
    if is_new:
        return "[NEW]"
    if streak >= 10:
        return f"[{streak}d★]"
    return f"[{streak}d]"