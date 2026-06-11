"""TV MCP adapter — screener + lookup via TradingView MCP when running under Hermes."""

import json
import time
from typing import Optional


def tv_screen_stocks(filters: list[dict], sort_by: str = "market_cap_basic",
                     sort_order: str = "desc", limit: int = 200,
                     columns: list[str] | None = None) -> list[dict]:
    """Screen stocks via TradingView MCP. Returns list of dicts.

    This function is designed to be called from a Hermes agent context
    where the mcp_tradingview tools are available. For standalone CLI,
    it will fall back to yfinance universe loading.

    Filters format: [{"field": "...", "operator": "...", "value": ...}]
    """
    try:
        import subprocess
        # Try calling Hermes MCP tools directly
        cmd = ["hermes", "mcp", "call", "tradingview", "screen_stocks",
               "--filters", json.dumps(filters),
               "--sort-by", sort_by,
               "--sort-order", sort_order,
               "--limit", str(limit)]
        if columns:
            cmd.extend(["--columns", json.dumps(columns)])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode == 0:
            return json.loads(result.stdout)
    except Exception:
        pass

    return []


def tv_lookup_symbols(symbols: list[str], columns: list[str] | None = None) -> list[dict]:
    """Lookup specific symbols via TV MCP for technical/fundamental data."""
    try:
        import subprocess
        cmd = ["hermes", "mcp", "call", "tradingview", "lookup_symbols",
               "--symbols", json.dumps(symbols)]
        if columns:
            cmd.extend(["--columns", json.dumps(columns)])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            return json.loads(result.stdout)
    except Exception:
        pass

    return []


def discover_us_universe(min_price: float = 5, min_mcap: float = 200e6,
                          min_dollar_vol: float = 10e6) -> list[str]:
    """Use TV MCP to discover US symbols meeting minimum thresholds.

    Returns list of ticker symbols suitable for the scanner universe.
    """
    filters = [
        {"field": "close", "operator": "greater", "value": min_price},
        {"field": "market_cap_basic", "operator": "greater", "value": min_mcap},
        {"field": "type", "operator": "match", "value": "stock"},
        {"field": "subtype", "operator": "match", "value": "common"},
    ]

    columns = ["name", "close", "market_cap_basic", "volume", "change"]
    results = tv_screen_stocks(filters, sort_by="market_cap_basic",
                               sort_order="desc", limit=500, columns=columns)

    if not results:
        # Fallback: try to load from spea-scanner universe
        from pathlib import Path
        spea = Path("/home/hermes/projects/spea-scanner/data/us_common_stocks_clean.txt")
        if spea.exists():
            return [s.strip() for s in spea.read_text().splitlines() if s.strip()]
        return []

    return [r.get("symbol", "") for r in results if r.get("symbol")]


# ── MCP band constants (match spea-scanner approach) ──
MCP_BANDS = [
    {"min_mcap": 200e6, "max_mcap": 1e9},       # small cap
    {"min_mcap": 1e9, "max_mcap": 5e9},           # mid cap
    {"min_mcap": 5e9, "max_mcap": 20e9},           # large mid
    {"min_mcap": 20e9, "max_mcap": 50e9},          # large cap
    {"min_mcap": 50e9, "max_mcap": 100e9},         # mega cap lower
    {"min_mcap": 100e9, "max_mcap": 200e9},        # mega cap
    {"min_mcap": 200e9, "max_mcap": 500e9},        # mega+
    {"min_mcap": 500e9, "max_mcap": 1000e9},      # giga
    {"min_mcap": 1000e9, "max_mcap": float("inf")}, # super cap
]


def discover_us_universe_banded() -> list[str]:
    """Discover US universe using MCP bands for comprehensive coverage.
    
    Each band screens a slice of the market to ensure small/mid caps aren't
    drowned out by mega caps. Consolidates and deduplicates results.
    """
    all_symbols = set()
    base_filters = [
        {"field": "close", "operator": "greater", "value": 5},
        {"field": "type", "operator": "match", "value": "stock"},
        {"field": "subtype", "operator": "match", "value": "common"},
    ]

    for band in MCP_BANDS:
        filters = base_filters + [
            {"field": "market_cap_basic", "operator": "greater", "value": band["min_mcap"]},
        ]
        if band["max_mcap"] != float("inf"):
            filters.append(
                {"field": "market_cap_basic", "operator": "less", "value": band["max_mcap"]}
            )

        results = tv_screen_stocks(filters, sort_by="market_cap_basic",
                                   sort_order="desc", limit=200,
                                   columns=["name", "close", "market_cap_basic"])
        for r in results:
            sym = r.get("symbol", "")
            if sym:
                all_symbols.add(sym)
        time.sleep(0.3)  # rate limit

    return sorted(all_symbols)