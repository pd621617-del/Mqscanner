"""Pre-screen universe using TradingView MCP bands.

Standalone script that calls TV MCP server directly to collect
all liquid US common stocks with mcap >= $200M and dollar vol >= $80M.

Usage: python prescreen_mcp.py
Output: data/us_universe_prescreened.txt
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TV = "/home/hermes/.local/lib/node_modules/tradingview-mcp-server/dist/index.js"
OUTPUT_FILE = Path(__file__).parent / "data" / "us_universe_prescreened.txt"

BANDS = [
    # Cap at $500B to exclude mega-mega caps (Magnificent 7, etc.)
    ("$100B-$500B",       100e9, 500e9),
    ("$50B-$100B",        50e9, 100e9),
    # Split $20B-$50B into 3 sub-bands
    ("$35B-$50B",        35e9, 50e9),
    ("$25B-$35B",        25e9, 35e9),
    ("$20B-$25B",        20e9, 25e9),
    # Split $10B-$20B into 2 sub-bands
    ("$15B-$20B",        15e9, 20e9),
    ("$10B-$15B",        10e9, 15e9),
    ("$7B-$10B",          7e9, 10e9),
    # Split $5B-$7B into 2 sub-bands
    ("$6B-$7B",           6e9, 7e9),
    ("$5B-$6B",           5e9, 6e9),
    ("$4B-$5B",           4e9, 5e9),
    # Split $3B-$4B into 2 sub-bands (dense zone)
    ("$3.5B-$4B",       3.5e9, 4e9),
    ("$3B-$3.5B",         3e9, 3.5e9),
    # Split $2B-$3B into 2 sub-bands (dense zone)
    ("$2.5B-$3B",       2.5e9, 3e9),
    ("$2B-$2.5B",         2e9, 2.5e9),
    # Split $1.5B-$2B into 2 sub-bands
    ("$1.75B-$2B",     1.75e9, 2e9),
    ("$1.5B-$1.75B",   1.5e9, 1.75e9),
    # Split $1B-$1.5B into 2 sub-bands
    ("$1.25B-$1.5B",   1.25e9, 1.5e9),
    ("$1B-$1.25B",       1e9, 1.25e9),
    # Split $600M-$1B into 2 sub-bands
    ("$800M-$1B",       800e6, 1e9),
    ("$600M-$800M",     600e6, 800e6),
    # Split $350M-$600M into 2 sub-bands
    ("$475M-$600M",    475e6, 600e6),
    ("$350M-$475M",    350e6, 475e6),
    # New lower band for QULL coverage
    ("$200M-$350M",    200e6, 350e6),
]

PREFILTER = [
    {"field": "typespecs", "operator": "has", "value": ["common"]},
    {"field": "close", "operator": "greater", "value": 5},
    {"field": "exchange", "operator": "in_range", "value": ["NASDAQ", "NYSE"]},
    {"field": "typespecs", "operator": "has_none_of", "value": ["adr", "etf", "trust", "right", "warrant", "unit"]},
    {"field": "market_cap_basic", "operator": "greater_or_equal", "value": 100000000},
    {"field": "volume", "operator": "greater", "value": 300000},
]

COLS = ["name", "close", "market_cap_basic", "volume", "average_volume_10d_calc", "sector"]

MIN_DOLLAR_VOL = 50_000_000                  # methodology uses mcap+ADR, not dollar vol


async def collect_band(session, band_name, lo, hi):
    """Collect symbols from one market-cap band."""
    band_filter = [{"field": "market_cap_basic", "operator": "in_range", "value": [int(lo), int(hi)]}]
    all_filters = PREFILTER + band_filter

    res = await session.call_tool("screen_stocks", {
        "filters": all_filters,
        "markets": ["america"],
        "sort_by": "market_cap_basic",
        "sort_order": "desc",
        "limit": 200,
        "columns": COLS,
    })
    data = json.loads(res.content[0].text)
    stocks = data.get("stocks", [])
    total = data.get("total_count", 0)

    added = 0
    skipped_dv = 0
    results = {}

    for s in stocks:
        ticker = s.get("name", "")
        close = s.get("close", 0)
        mcap = s.get("market_cap_basic", 0)
        avg_vol = s.get("average_volume_10d_calc")
        vol = s.get("volume", 0)
        sector = s.get("sector", "")
        industry = s.get("industry", "")

        if not ticker or "." in ticker:
            continue

        # Exclude Financials sector and industries (banks, insurance, etc.)
        if sector == "Finance":
            continue
        if any(x in industry for x in ["Bank", "Insurance", "Finance", "Capital Markets", "Asset Management"]):
            continue

        # Dollar volume check
        if avg_vol and avg_vol > 0:
            dollar_vol = close * avg_vol
        else:
            dollar_vol = close * vol

        if dollar_vol < MIN_DOLLAR_VOL:
            skipped_dv += 1
            continue

        results[ticker] = {"close": close, "mcap": mcap, "dollar_vol": dollar_vol}
        added += 1

    print(f"  {band_name}: {total} total, {added} passed, {skipped_dv} skipped (low $vol)")
    if total > 200:
        print(f"    WARNING: {total} stocks in band but only 200 returned!")
    return results


async def main():
    print("=== MQ-Scanner Universe Pre-Screen ===")
    print(f"Filters: mcap >= $200M, price >= $5, vol > 300K, dollar_vol >= ${MIN_DOLLAR_VOL/1e6:.0f}M")
    print(f"Exchanges: NASDAQ, NYSE, NYSE ARCA, NYSE MKT")
    print()

    all_stocks = {}

    params = StdioServerParameters(command="node", args=[TV])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()

            for band_name, lo, hi in BANDS:
                try:
                    band_stocks = await collect_band(session, band_name, lo, hi)
                    # Merge (keep highest mcap)
                    for ticker, info in band_stocks.items():
                        if ticker not in all_stocks or info["mcap"] > all_stocks[ticker]["mcap"]:
                            all_stocks[ticker] = info
                except Exception as e:
                    print(f"  {band_name}: ERROR - {e}")

                await asyncio.sleep(0.6)

    # Sort by market cap descending
    sorted_stocks = sorted(all_stocks.items(), key=lambda x: x[1]["mcap"], reverse=True)

    # Write output
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        for ticker, info in sorted_stocks:
            f.write(f"{ticker}\n")

    print(f"\n=== DONE ===")
    print(f"Total unique symbols: {len(all_stocks)}")
    print(f"Output: {OUTPUT_FILE}")
    print(f"\nTop 20 by mcap:")
    for ticker, info in sorted_stocks[:20]:
        print(f"  {ticker:6s}  mcap=${info['mcap']/1e9:7.1f}B  $vol=${info['dollar_vol']/1e6:8.1f}M")


if __name__ == "__main__":
    asyncio.run(main())