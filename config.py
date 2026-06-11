"Configuration — thresholds, universe, provider limits."

from dataclasses import dataclass, field
from pathlib import Path

PROJECT = Path(__file__).parent
DATA_DIR = PROJECT / "data"
CACHE_DIR = PROJECT / "cache"
OUTPUT_DIR = PROJECT / "output"

US_UNIVERSE_FILE = DATA_DIR / "us_universe_prescreened.txt"
US_UNIVERSE_RAW_FILE = DATA_DIR / "us_universe.txt"

# ── Universe hygiene ──
MIN_PRICE = 5
MIN_DOLLAR_VOL = 50_000_000
MIN_HISTORY_DAYS = 252            # need 200d MA + buffer
EXCLUDE_ETF_DEFAULT = True
EXCLUDE_WARRANTS_DEFAULT = True
EXCLUDE_AMEX_DEFAULT = True                    # Qullamaggie: NASDAQ + NYSE only, no AMEX

# ── TV MCP ──
TV_MCP_RATE_LIMIT = 5            # requests per minute
TV_MCP_CACHE_TTL = 300           # seconds

# ── yfinance ──
YF_BATCH_SIZE = 50
YF_PAUSE_BETWEEN_BATCHES = 0.5   # seconds
YF_BATCH_TIMEOUT = 90             # seconds per batch download
YF_DAILY_TTL_HOURS = 16          # cache TTL for daily OHLCV
YF_FUNDAMENTALS_TTL_DAYS = 5     # cache TTL for fundamentals

# ── Strategy configs live in their scanner modules ────────
# MinerviniConfig  → scanners/minervini.py  (canonical)
# QullConfig       → scanners/qullamaggie.py (canonical)
# Importing from config.py is deprecated.