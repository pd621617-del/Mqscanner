#!/usr/bin/env python3
"""Refresh stale fundamentals cache entries that lack new fields (country, sector, quote_type).

Run once after adding new fields to Fundamentals model. Takes ~2-3 min for 5,600 symbols.
"""
from __future__ import annotations
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cache import get_cached, set_cached
from models import Fundamentals
from config import YF_FUNDAMENTALS_TTL_DAYS

import yfinance as yf

REFRESH_BATCH = 5
BATCH_SLEEP = 1.0  # seconds between batches

def main():
    # Collect stale symbols from cache
    import sqlite3
    from pathlib import Path
    db = Path(__file__).parent / "cache" / "market_data.db"
    conn = sqlite3.connect(str(db))
    rows = conn.execute(
        "SELECT symbol, data FROM cache WHERE provider='yf_fund' AND interval='quarter'"
    ).fetchall()
    conn.close()

    import json
    stale = []
    for sym, data_json in rows:
        try:
            data = json.loads(data_json)
            if not data.get("country") or not data.get("quote_type"):
                stale.append(sym)
        except Exception:
            stale.append(sym)

    print(f"Found {len(stale)} stale fundamentals to refresh (out of {len(rows)} total)")

    refreshed = 0
    errors = 0
    for i in range(0, len(stale), REFRESH_BATCH):
        batch = stale[i:i + REFRESH_BATCH]
        for sym in batch:
            try:
                ticker = yf.Ticker(sym)
                info = ticker.info or {}
                fund = Fundamentals(
                    symbol=sym,
                    market_cap=info.get("marketCap"),
                    eps_growth_yoy=info.get("earningsGrowth"),
                    revenue_growth_yoy=info.get("revenueGrowth"),
                    roe=info.get("returnOnEquity"),
                    net_margin=info.get("profitMargins"),
                    debt_to_equity=info.get("debtToEquity"),
                    piotroski_fscore=None,
                    earnings_date=None,
                    sector=info.get("sector"),
                    industry=info.get("industry"),
                    quote_type=info.get("quoteType"),
                    country=info.get("country"),
                )
                set_cached("yf_fund", sym, "quarter", fund.model_dump(mode="json"),
                           ttl_seconds=YF_FUNDAMENTALS_TTL_DAYS * 86400)
                refreshed += 1
            except Exception as e:
                errors += 1

            if (i + batch.index(sym) + 1) % 50 == 0:
                pct = (i + batch.index(sym) + 1) / len(stale) * 100
                print(f"  {i + batch.index(sym) + 1}/{len(stale)} ({pct:.0f}%) — {refreshed} ok, {errors} errors")

        time.sleep(BATCH_SLEEP)

    print(f"\nDone. Refreshed {refreshed}/{len(stale)} symbols ({errors} errors)")


if __name__ == "__main__":
    main()
