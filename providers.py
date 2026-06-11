"""Data providers — yfinance daily OHLCV + TV MCP for screening/technical data."""

import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import yfinance as yf

from cache import get_cached, set_cached
from config import (
    YF_BATCH_SIZE, YF_PAUSE_BETWEEN_BATCHES,
    YF_BATCH_TIMEOUT,
    YF_DAILY_TTL_HOURS, YF_FUNDAMENTALS_TTL_DAYS,
)
from models import DailyBar, DailyBars, Fundamentals

DATA_DIR = Path(__file__).parent / "data"


def load_universe(filepath: Optional[str] = None) -> list[str]:
    """Load symbol universe from file, one symbol per line."""
    from config import US_UNIVERSE_FILE
    path = Path(filepath) if filepath else US_UNIVERSE_FILE
    if not path.exists():
        # Fall back to prescreened, then raw, then spea-scanner
        fallbacks = [
            Path(__file__).parent / "data" / "us_universe_prescreened.txt",
            Path(__file__).parent / "data" / "us_universe.txt",
            Path("/home/hermes/projects/spea-scanner/data/us_common_stocks_clean.txt"),
        ]
        for fb in fallbacks:
            if fb.exists():
                symbols = [s.strip() for s in fb.read_text().splitlines() if s.strip() and not s.startswith("#")]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(symbols))
                return symbols
        return []
    return [s.strip() for s in path.read_text().splitlines() if s.strip() and not s.startswith("#")]


def fetch_daily_batch(symbols: list[str], period: str = "1y") -> dict[str, DailyBars]:
    """Fetch daily OHLCV for a batch of symbols using yfinance."""
    results: dict[str, DailyBars] = {}
    total = len(symbols)

    for i in range(0, total, YF_BATCH_SIZE):
        batch = symbols[i:i + YF_BATCH_SIZE]
        batch_num = i // YF_BATCH_SIZE + 1
        print(f"  Fetching daily bars batch {batch_num} ({len(batch)} symbols)...")

        # Check cache per symbol
        uncached = []
        for sym in batch:
            cached = get_cached("yf_daily", sym, period)
            if cached:
                results[sym] = DailyBars(**cached)
            else:
                uncached.append(sym)

        if not uncached:
            continue

        # Fetch uncached with threading timeout
        download_result = [None]
        download_error = [None]

        def _do_download():
            try:
                download_result[0] = yf.download(
                    uncached, period=period, group_by="ticker",
                    auto_adjust=True, threads=False,
                )
            except Exception as e:
                download_error[0] = e

        import threading
        t = threading.Thread(target=_do_download, daemon=True)
        t.start()
        t.join(timeout=YF_BATCH_TIMEOUT)

        if t.is_alive():
            print(f"  yfinance batch {batch_num} timed out after {YF_BATCH_TIMEOUT}s, skipping")
            continue

        if download_error[0] is not None:
            print(f"  yfinance error: {download_error[0]}")
            continue

        raw = download_result[0]
        if raw is None:
            continue

        for sym in uncached:
            try:
                if len(uncached) == 1:
                    df = raw
                else:
                    df = raw[sym] if sym in raw.columns.get_level_values(0) else None

                if df is None or df.empty:
                    continue

                bars = []
                for idx, row in df.iterrows():
                    if row.get("Close") is None:
                        continue
                    bars.append(DailyBar(
                        date=idx.date() if hasattr(idx, "date") else idx,
                        open=float(row["Open"] or 0),
                        high=float(row["High"] or 0),
                        low=float(row["Low"] or 0),
                        close=float(row["Close"] or 0),
                        volume=int(row.get("Volume", 0) or 0),
                    ))

                if bars:
                    db = DailyBars(symbol=sym, bars=bars, provider="yfinance")
                    results[sym] = db
                    set_cached("yf_daily", sym, period, db.model_dump(mode="json"),
                               ttl_seconds=YF_DAILY_TTL_HOURS * 3600)
            except Exception:
                continue

        if i + YF_BATCH_SIZE < total:
            time.sleep(YF_PAUSE_BETWEEN_BATCHES)

    return results


def fetch_fundamentals(symbol: str) -> Optional[Fundamentals]:
    """Fetch fundamental data for a single symbol."""
    cached = get_cached("yf_fund", symbol, "quarter")
    if cached:
        return Fundamentals(**cached)

    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info or {}
        
        # Get earnings date
        earnings_date = None
        if "earningsDate" in info and info["earningsDate"]:
            ed = info["earningsDate"]
            if isinstance(ed, (int, float)):
                from datetime import datetime
                earnings_date = datetime.fromtimestamp(ed).date()
            elif isinstance(ed, (list, tuple)) and len(ed) > 0:
                ed = ed[0]
                if isinstance(ed, (int, float)):
                    from datetime import datetime
                    earnings_date = datetime.fromtimestamp(ed).date()
        
        fund = Fundamentals(
            symbol=symbol,
            market_cap=info.get("marketCap"),
            eps_growth_yoy=info.get("earningsGrowth"),
            revenue_growth_yoy=info.get("revenueGrowth"),
            roe=info.get("returnOnEquity"),
            net_margin=info.get("profitMargins"),
            debt_to_equity=info.get("debtToEquity"),
            piotroski_fscore=None,  # yfinance doesn't provide this
            earnings_date=earnings_date,
            country=info.get("country"),
            sector=info.get("sector"),
            industry=info.get("industry"),
            quote_type=info.get("quoteType"),
        )
        set_cached("yf_fund", symbol, "quarter", fund.model_dump(mode="json"),
                   ttl_seconds=YF_FUNDAMENTALS_TTL_DAYS * 86400)
        return fund
    except Exception:
        return None


def tv_mcp_lookup(symbols: list[str], columns: list[str] | None = None) -> list[dict]:
    """Use TradingView MCP to lookup symbols. Returns list of dicts."""
    # This is a thin wrapper — the actual MCP call happens in the scanner
    # using the mcp_tradingview_lookup_symbols tool when run via Hermes
    # For standalone CLI, we'll use yfinance as fallback
    print("  Note: TV MCP requires Hermes agent. Using yfinance fallback.")
    return []


def tv_mcp_screen(filters: list[dict], sort_by: str = "market_cap_basic",
                   sort_order: str = "desc", limit: int = 200) -> list[dict]:
    """Use TradingView MCP to screen stocks. Returns list of dicts."""
    # Same as above — thin wrapper for MCP calls
    print("  Note: TV MCP screen requires Hermes agent. Using yfinance fallback.")
    return []
