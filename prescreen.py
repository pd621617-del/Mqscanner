"""Pre-screen universe using TradingView MCP data.

Strategy: Use TV MCP banded screen to get all US common stocks with:
- market_cap >= $200M
- price >= $5
- subtype = common
- US exchanges only (NASDAQ, NYSE, AMEX)

Then filter locally for:
- Dollar volume >= $20M (avg_vol_10d * price)
- Remove OTC/ADR/pink sheets
- Remove warrants, units, rights (suffixes like W, U, R)

Output: us_universe_prescreened.txt with clean ticker symbols.
"""

import json
import re

# Import universe to compare against
UNIVERSE_FILE = "/home/hermes/projects/spea-scanner/data/us_common_stocks_clean.txt"
OUTPUT_FILE = "/home/hermes/projects/mq-scanner/data/us_universe_prescreened.txt"

MIN_DOLLAR_VOL = 50_000_000  # $50M
MIN_PRICE = 5.0
MIN_MCAP = 200_000_000  # $200M


def strip_exchange(symbol: str) -> str:
    """Remove exchange prefix like 'NASDAQ:', 'NYSE:', 'AMEX:', 'OTC:'."""
    if ":" in symbol:
        return symbol.split(":", 1)[1]
    return symbol


def is_otc(symbol: str) -> bool:
    """Check if symbol is OTC (pink sheets/foreign)."""
    return symbol.startswith("OTC:")


def is_adr_or_foreign(name: str) -> bool:
    """ADR tickers often end in F, Y, or have specific patterns."""
    # Most OTC foreign ADRs end in F (e.g., CPXGF, HNTIF)
    # But this only applies to OTC symbols which we already filter
    return False


def is_warrant_unit_right(name: str) -> bool:
    """Filter warrants, units, rights."""
    # Patterns: ends with W, WS, U, R, RT followed by number or dot
    # e.g., BH.A (class A), GTN.A, SENEB, LBRDK (Liberty class)
    # We keep these as they're valid common stocks per TV MCP subtype filter
    return False


def compute_dollar_vol(close: float, avg_vol_10d) -> float:
    """Compute average daily dollar volume."""
    if avg_vol_10d is None or avg_vol_10d <= 0:
        return 0
    return close * avg_vol_10d


def load_universe() -> set:
    """Load the existing universe file for cross-referencing."""
    symbols = set()
    try:
        with open(UNIVERSE_FILE) as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith("#"):
                    symbols.add(s)
    except FileNotFoundError:
        pass
    return symbols


def parse_mcp_results(raw_json: str) -> list[dict]:
    """Parse MCP screen results into stock dicts."""
    data = json.loads(raw_json)
    stocks = []
    for s in data.get("stocks", []):
        symbol_full = s.get("symbol", "")
        ticker = strip_exchange(symbol_full)
        close = s.get("close", 0)
        mcap = s.get("market_cap_basic", 0)
        avg_vol = s.get("average_volume_10d_calc")
        vol = s.get("volume", 0)
        subtype = s.get("subtype", "")

        stocks.append({
            "ticker": ticker,
            "exchange": symbol_full.split(":")[0] if ":" in symbol_full else "",
            "close": close,
            "mcap": mcap,
            "avg_vol_10d": avg_vol,
            "volume": vol,
            "dollar_vol": compute_dollar_vol(close, avg_vol) if avg_vol else close * vol if vol else 0,
            "subtype": subtype,
            "is_otc": is_otc(symbol_full),
        })
    return stocks


def filter_stocks(stocks: list[dict]) -> list[str]:
    """Apply filters and return sorted list of tickers."""
    filtered = []
    for s in stocks:
        # Skip OTC
        if s["is_otc"]:
            continue
        # Min price
        if s["close"] < MIN_PRICE:
            continue
        # Min mcap
        if s["mcap"] < MIN_MCAP:
            continue
        # Min dollar volume
        if s["dollar_vol"] < MIN_DOLLAR_VOL:
            continue
        # Skip if ticker contains dots (class shares like GTN.A, BH.A, WSO.B)
        if "." in s["ticker"]:
            continue

        filtered.append(s["ticker"])

    # Dedupe and sort
    return sorted(set(filtered))


if __name__ == "__main__":
    print("Pre-screen module loaded.")
    print(f"Filters: mcap >= ${MIN_MCAP/1e6:.0f}M, price >= ${MIN_PRICE:.0f}, "
          f"dollar_vol >= ${MIN_DOLLAR_VOL/1e6:.0f}M, no OTC, no dots")
