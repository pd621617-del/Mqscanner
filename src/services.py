"""Service layer — wires MCP handlers to real scanner functions.

All functions return JSON-serializable results (no pydantic models, no datetime).
Cache-first: reads from SQLite, yfinance fallback only when cache miss.
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path
from typing import Any

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Add pullback-scanner to path for cross-project imports
PULLBACK_ROOT = Path("/home/hermes/projects/pullback-scanner")
if PULLBACK_ROOT.exists():
    sys.path.insert(0, str(PULLBACK_ROOT))

log = logging.getLogger(__name__)

# =============================================================================
# Helpers
# =============================================================================

def _to_serializable(obj: Any) -> Any:
    """Convert object to JSON-serializable format."""
    if obj is None:
        return None
    if isinstance(obj, (int, float, str, bool, list, dict)):
        # Recursively convert nested structures
        if isinstance(obj, list):
            return [_to_serializable(item) for item in obj]
        if isinstance(obj, dict):
            return {k: _to_serializable(v) for k, v in obj.items()}
        return obj
    # Handle datetime
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    # Handle pydantic models
    if hasattr(obj, "model_dump"):
        return _to_serializable(obj.model_dump())
    if hasattr(obj, "dict"):
        return _to_serializable(obj.dict())
    # Handle dataclasses
    if hasattr(obj, "__dataclass_fields__"):
        from dataclasses import asdict
        return _to_serializable(asdict(obj))
    # Fallback: string representation
    return str(obj)


def _load_cache_bars(symbols: list[str], days: int = 252) -> dict[str, Any]:
    """Load daily bars from SQLite cache (mq-scanner cache_reader)."""
    try:
        from cache_reader import load_all_bars
        cache_result = load_all_bars()
        
        # Filter to requested symbols
        result = {}
        for sym in symbols:
            if sym in cache_result:
                result[sym] = cache_result[sym]
        
        log.info(f"Cache loaded: {len(result)}/{len(symbols)} symbols")
        return result
    except Exception as e:
        log.error(f"Cache load error: {e}")
        return {}


def _load_universe(path: str | None = None) -> list[str]:
    """Load symbol universe from file."""
    try:
        from providers import load_universe
        return load_universe(path)
    except Exception as e:
        log.error(f"Universe load error: {e}")
        return []


# =============================================================================
# Service Functions
# =============================================================================

def discover_universe(args: dict) -> list[dict]:
    """Discover US stocks by market-cap bands.
    
    Returns list of {symbol, close, market_cap, dollar_vol}.
    """
    bands = args.get("bands", [])
    exclude_financials = args.get("exclude_financials", True)
    min_dollar_vol = args.get("min_dollar_vol", 50_000_000)
    
    log.info(f"discover_universe: {len(bands)} bands, exclude_financials={exclude_financials}")
    
    # Use prescreen_mcp band discovery
    try:
        from prescreen_mcp import BANDS as PRESCREEN_BANDS, collect_band
        import asyncio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        
        TV = "/home/hermes/.local/lib/node_modules/tradingview-mcp-server/dist/index.js"
        
        # Use default bands if none provided
        if not bands:
            bands = [
                {"min_mcap": 100e9, "max_mcap": 500e9},
                {"min_mcap": 50e9, "max_mcap": 100e9},
                {"min_mcap": 20e9, "max_mcap": 50e9},
                {"min_mcap": 10e9, "max_mcap": 20e9},
                {"min_mcap": 5e9, "max_mcap": 10e9},
                {"min_mcap": 2e9, "max_mcap": 5e9},
                {"min_mcap": 1e9, "max_mcap": 2e9},
                {"min_mcap": 500e6, "max_mcap": 1e9},
                {"min_mcap": 200e6, "max_mcap": 500e6},
            ]
        
        all_stocks = {}
        
        async def collect():
            params = StdioServerParameters(command="node", args=[TV])
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    
                    for band in bands:
                        band_name = f"${band['min_mcap']/1e9:.0f}B-${band['max_mcap']/1e9:.0f}B"
                        band_filter = [
                            {"field": "typespecs", "operator": "has", "value": ["common"]},
                            {"field": "close", "operator": "greater", "value": 5},
                            {"field": "exchange", "operator": "in_range", "value": ["NASDAQ", "NYSE"]},
                            {"field": "market_cap_basic", "operator": "in_range", "value": [int(band["min_mcap"]), int(band["max_mcap"])]},
                        ]
                        
                        if exclude_financials:
                            band_filter.append(
                                {"field": "sector", "operator": "not_equal", "value": "Finance"}
                            )
                        
                        res = await session.call_tool("screen_stocks", {
                            "filters": band_filter,
                            "markets": ["america"],
                            "sort_by": "market_cap_basic",
                            "sort_order": "desc",
                            "limit": 200,
                            "columns": ["name", "close", "market_cap_basic", "volume", "average_volume_10d_calc"],
                        })
                        
                        import json
                        data = json.loads(res.content[0].text)
                        stocks = data.get("stocks", [])
                        
                        for s in stocks:
                            ticker = s.get("name", "")
                            if not ticker or "." in ticker:
                                continue
                            
                            close = s.get("close", 0)
                            avg_vol = s.get("average_volume_10d_calc") or s.get("volume", 0)
                            dollar_vol = close * avg_vol if avg_vol else 0
                            mcap = s.get("market_cap_basic", 0)
                            
                            if dollar_vol < min_dollar_vol:
                                continue
                            
                            if ticker not in all_stocks or mcap > all_stocks[ticker]["market_cap"]:
                                all_stocks[ticker] = {
                                    "symbol": ticker,
                                    "close": close,
                                    "market_cap": mcap,
                                    "dollar_vol": dollar_vol,
                                }
                        
                        await asyncio.sleep(0.5)  # Rate limit
        
        asyncio.run(collect())
        
        log.info(f"discover_universe: found {len(all_stocks)} symbols")
        return list(all_stocks.values())
        
    except Exception as e:
        log.exception(f"discover_universe error: {e}")
        # Fallback: load from local universe file
        try:
            symbols = _load_universe()
            return [{"symbol": s} for s in symbols[:100]]
        except:
            return []


def lookup_symbols(args: dict) -> list[dict]:
    """Fetch data for specific symbols.
    
    Returns list of {symbol, close, volume, market_cap, eps_growth, ...}.
    """
    symbols = args.get("symbols", [])
    columns = args.get("columns", None)
    
    log.info(f"lookup_symbols: {len(symbols)} symbols, columns={columns}")
    
    if not symbols:
        return []
    
    try:
        from providers_tv import tv_lookup_symbols
        result = tv_lookup_symbols(symbols, columns)
        return _to_serializable(result)
    except Exception as e:
        log.error(f"lookup_symbols TV error: {e}")
        # Fallback to yfinance
        try:
            import yfinance as yf
            results = []
            for sym in symbols:
                try:
                    ticker = yf.Ticker(sym)
                    info = ticker.info or {}
                    results.append({
                        "symbol": sym,
                        "close": info.get("previousClose", 0),
                        "market_cap": info.get("marketCap"),
                        "sector": info.get("sector"),
                        "industry": info.get("industry"),
                    })
                except:
                    continue
            return results
        except Exception as e2:
            log.error(f"lookup_symbols yfinance error: {e2}")
            return []


def scan_surf(args: dict) -> list[dict]:
    """Find EMA9/21 pullback candidates.
    
    Returns list of {ticker, price, ema9, ema21, score, ...}.
    """
    universe = args.get("universe", [])
    min_adr_pct = args.get("min_adr_pct", 3.5)
    max_extended_pct = args.get("max_extended_pct", 3.0)
    
    log.info(f"scan_surf: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        # Load cache
        from cache_reader import load_all_bars
        from models import DailyBars
        
        cache_result = load_all_bars()
        
        # Filter to universe
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                # Convert to DailyBars
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        if not universe_data:
            log.warning("scan_surf: no cache data")
            return []
        
        # Run scanner
        from scanners.surf import scan_surf as _scan_surf, SurfConfig
        
        cfg = SurfConfig(
            min_adr_pct=min_adr_pct,
            surf_max_ema21_break_pct=max_extended_pct,
        )
        
        results = _scan_surf(universe_data, cfg)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_surf error: {e}")
        return []


def scan_qull_ep(args: dict) -> list[dict]:
    """Find Qullamaggie Episodic Pivot breakouts."""
    universe = args.get("universe", [])
    ep_gap_threshold = args.get("ep_gap_threshold", 5.0)
    ep_vol_surge_min = args.get("ep_vol_surge_min", 1.5)
    
    log.info(f"scan_qull_ep: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        from cache_reader import load_all_bars
        from models import DailyBars
        from scanners.qullamaggie import scan_ep, QullConfig
        
        cache_result = load_all_bars()
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        cfg = QullConfig(ep_gap_threshold=ep_gap_threshold, ep_vol_surge_min=ep_vol_surge_min)
        results = scan_ep(universe_data, cfg)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_qull_ep error: {e}")
        return []


def scan_qull_parabolic(args: dict) -> list[dict]:
    """Find Qullamaggie parabolic short setups."""
    universe = args.get("universe", [])
    para_climax_min_gain = args.get("para_climax_min_gain", 50.0)
    para_rollover_min = args.get("para_rollover_min", 25.0)
    
    log.info(f"scan_qull_parabolic: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        from cache_reader import load_all_bars
        from models import DailyBars
        from scanners.qullamaggie import scan_parabolic, QullConfig
        
        cache_result = load_all_bars()
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        cfg = QullConfig(para_climax_min_gain=para_climax_min_gain, para_rollover_min=para_rollover_min)
        results = scan_parabolic(universe_data, cfg)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_qull_parabolic error: {e}")
        return []


def scan_qull_breakout(args: dict) -> list[dict]:
    """Find Qullamaggie breakout/flag setups."""
    universe = args.get("universe", [])
    breakout_prior_move_min_pct = args.get("breakout_prior_move_min_pct", 30.0)
    flag_min_days = args.get("flag_min_days", 5)
    
    log.info(f"scan_qull_breakout: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        from cache_reader import load_all_bars
        from models import DailyBars
        from scanners.qullamaggie import scan_breakout, QullConfig
        
        cache_result = load_all_bars()
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        cfg = QullConfig(breakout_prior_move_min_pct=breakout_prior_move_min_pct)
        cfg.breakout_flag_min_days = flag_min_days
        results = scan_breakout(universe_data, cfg)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_qull_breakout error: {e}")
        return []


def scan_minervini(args: dict) -> list[dict]:
    """Find Minervini SEPA trend leaders with VCP bases."""
    universe = args.get("universe", [])
    use_fundamentals = args.get("use_fundamentals", True)
    min_eps_growth_yoy = args.get("min_eps_growth_yoy", 20.0)
    base_weeks_min = args.get("base_weeks_min", 8)
    
    log.info(f"scan_minervini: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        from cache_reader import load_all_bars, load_fundamentals_metadata
        from models import DailyBars
        from scanners.minervini import scan, MinerviniConfig
        
        cache_result = load_all_bars()
        metadata = load_fundamentals_metadata()
        
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        cfg = MinerviniConfig(
            use_fundamentals=use_fundamentals,
            min_eps_growth_yoy=min_eps_growth_yoy,
            base_weeks_min=base_weeks_min,
        )
        
        results = scan(universe_data, cfg, metadata=metadata)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_minervini error: {e}")
        return []


def scan_pullback(args: dict) -> list[dict]:
    """Find tight-risk pullback candidates."""
    universe = args.get("universe", [])
    method = args.get("method", "all")
    rs_rank_min = args.get("rs_rank_min", 50)
    
    log.info(f"scan_pullback: {len(universe)} symbols, method={method}")
    
    if not universe:
        return []
    
    try:
        from pullback_scanner.scanner import run_scan
        from pullback_scanner.config import PullbackConfig
        
        cfg = PullbackConfig(
            method=method,
            rs_rank_min=rs_rank_min,
            cache_only=True,
        )
        
        result = run_scan(cfg)
        return _to_serializable(result.get("candidates", []))
        
    except Exception as e:
        log.exception(f"scan_pullback error: {e}")
        return []


def scan_sma50(args: dict) -> list[dict]:
    """Find SMA50 trend-following candidates."""
    universe = args.get("universe", [])
    sma50_trend_period = args.get("sma50_trend_period", 50)
    max_pullback_pct = args.get("max_pullback_pct", 5.0)
    
    log.info(f"scan_sma50: {len(universe)} symbols")
    
    if not universe:
        return []
    
    try:
        from cache_reader import load_all_bars
        from models import DailyBars
        from scanners.sma50_trend import scan_sma50_trend
        
        cache_result = load_all_bars()
        universe_data = {}
        for sym in universe:
            if sym in cache_result:
                bars_data = cache_result[sym]
                if isinstance(bars_data, dict) and "bars" in bars_data:
                    bars = []
                    for b in bars_data["bars"]:
                        from models import DailyBar
                        bars.append(DailyBar(**b))
                    universe_data[sym] = DailyBars(symbol=sym, bars=bars)
        
        results = scan_sma50_trend(universe_data)
        return _to_serializable(results)
        
    except Exception as e:
        log.exception(f"scan_sma50 error: {e}")
        return []


def get_market_regime(args: dict) -> dict:
    """Get SPY/QQQ market health context."""
    log.info("get_market_regime called")
    
    try:
        from market_regime import check_market_regime
        
        regime_pass, details = check_market_regime()
        
        # Map to mq-scanner format
        recommendation = "TRADE" if regime_pass else "CAUTION"
        regime = details.get("regime_status", "UNKNOWN")
        
        result = {
            "regime": regime,
            "recommendation": recommendation,
            "spy_price": details.get("spy_price"),
            "spy_200ma": details.get("spy_200ma"),
            "pct_above_200ma": details.get("pct_above_200ma"),
            "message": details.get("message"),
        }
        return _to_serializable(result)
        
    except Exception as e:
        log.exception(f"get_market_regime error: {e}")
        return {
            "regime": "error",
            "recommendation": "error",
            "spy_price": 0,
            "error": str(e),
        }
