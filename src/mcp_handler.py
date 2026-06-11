"""MCP Handler — JSON-RPC 2.0 server for mq-scanner.

Receives MCP protocol requests via STDIO, routes to service functions,
returns structured JSON responses. No subprocess spawning.
"""
from __future__ import annotations

import json
import logging
import sys
from typing import Any

# Configure logging to stderr (not stdout — breaks JSON-RPC)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger(__name__)

# MCP protocol version
MCP_VERSION = "2024-11-05"

# Server info
SERVER_INFO = {
    "name": "mq-scanner",
    "version": "0.1.0",
}

# Tool registry — populated at module load
TOOL_REGISTRY: dict[str, dict[str, Any]] = {}


# =============================================================================
# Tool Handlers (Phase 3 — wire to real services)
# =============================================================================

# Import services — handle both module and script execution
try:
    from .services import (
        discover_universe,
        lookup_symbols,
        scan_surf,
        scan_qull_ep,
        scan_qull_parabolic,
        scan_qull_breakout,
        scan_minervini,
        scan_pullback,
        scan_sma50,
        get_market_regime,
    )
except ImportError:
    from services import (
        discover_universe,
        lookup_symbols,
        scan_surf,
        scan_qull_ep,
        scan_qull_parabolic,
        scan_qull_breakout,
        scan_minervini,
        scan_pullback,
        scan_sma50,
        get_market_regime,
    )


# =============================================================================
# Tool Registration (Phase 2)
# =============================================================================

def register_tools():
    """Register all MCP tools with spec-compliant descriptions."""
    
    # 1. Universe Discovery
    register_tool(
        name="mq_universe_discover",
        description="Discover US stocks by market-cap bands. Returns ticker symbols meeting liquidity thresholds. bands: list of {min_mcap, max_mcap}. exclude_financials=true omits Finance sector.",
        input_schema={
            "type": "object",
            "properties": {
                "bands": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "min_mcap": {"type": "number"},
                            "max_mcap": {"type": "number"},
                        },
                    },
                    "description": "Market-cap bands to screen",
                },
                "exclude_financials": {
                    "type": "boolean",
                    "default": True,
                    "description": "Exclude Finance sector",
                },
                "min_dollar_vol": {
                    "type": "number",
                    "default": 50000000,
                    "description": "Minimum dollar volume",
                },
            },
        },
        handler=discover_universe,
    )
    
    # 2. Symbol Lookup
    register_tool(
        name="mq_lookup_symbols",
        description="Fetch data for specific symbols. Returns OHLCV, fundamentals, and technicals. columns: list of fields to return (close, volume, market_cap, eps_growth, etc.).",
        input_schema={
            "type": "object",
            "properties": {
                "symbols": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to lookup",
                },
                "columns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Fields to return",
                },
            },
            "required": ["symbols"],
        },
        handler=lookup_symbols,
    )
    
    # 3. Surf EMA9/21 Scanner
    register_tool(
        name="mq_scan_surf",
        description="Find EMA9/21 pullback candidates in strong uptrends. Returns stocks pulling back to EMA9/21 zone with MACD confirmation. min_adr_pct=3.5 filters low-volatility names.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "min_adr_pct": {
                    "type": "number",
                    "default": 3.5,
                    "description": "Minimum ADR %",
                },
                "max_extended_pct": {
                    "type": "number",
                    "default": 3.0,
                    "description": "Max % above EMA21",
                },
            },
            "required": ["universe"],
        },
        handler=scan_surf,
    )
    
    # 4. Qullamaggie Episodic Pivot
    register_tool(
        name="mq_scan_qull_ep",
        description="Find Qullamaggie Episodic Pivot breakouts. Returns stocks gapping up on volume surge from tight consolidation. ep_gap_threshold=5.0, ep_vol_surge_min=1.5.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "ep_gap_threshold": {
                    "type": "number",
                    "default": 5.0,
                    "description": "Minimum gap %",
                },
                "ep_vol_surge_min": {
                    "type": "number",
                    "default": 1.5,
                    "description": "Minimum volume surge",
                },
            },
            "required": ["universe"],
        },
        handler=scan_qull_ep,
    )
    
    # 5. Qullamaggie Parabolic Short
    register_tool(
        name="mq_scan_qull_parabolic",
        description="Find Qullamaggie parabolic short setups. Returns stocks that ran vertically then rolled over. para_climax_min_gain=50%, para_rollover_min=25%.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "para_climax_min_gain": {
                    "type": "number",
                    "default": 50.0,
                    "description": "Minimum climax gain %",
                },
                "para_rollover_min": {
                    "type": "number",
                    "default": 25.0,
                    "description": "Minimum rollover %",
                },
            },
            "required": ["universe"],
        },
        handler=scan_qull_parabolic,
    )
    
    # 6. Qullamaggie Breakout/Flag
    register_tool(
        name="mq_scan_qull_breakout",
        description="Find Qullamaggie breakout/flag setups. Returns stocks with pole+flag structure and volume dryup. breakout_prior_move_min_pct=30%, flag_min_days=5.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "breakout_prior_move_min_pct": {
                    "type": "number",
                    "default": 30.0,
                    "description": "Minimum pole advance %",
                },
                "flag_min_days": {
                    "type": "integer",
                    "default": 5,
                    "description": "Minimum flag length",
                },
            },
            "required": ["universe"],
        },
        handler=scan_qull_breakout,
    )
    
    # 7. Minervini SEPA
    register_tool(
        name="mq_scan_minervini",
        description="Find Minervini SEPA trend leaders with VCP bases. Returns stocks in strict SEPA tier or technical watch. use_fundamentals=true applies EPS/revenue filters.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "use_fundamentals": {
                    "type": "boolean",
                    "default": True,
                    "description": "Apply fundamental filters",
                },
                "min_eps_growth_yoy": {
                    "type": "number",
                    "default": 20.0,
                    "description": "Minimum EPS growth %",
                },
                "base_weeks_min": {
                    "type": "integer",
                    "default": 8,
                    "description": "Minimum base depth",
                },
            },
            "required": ["universe"],
        },
        handler=scan_minervini,
    )
    
    # 8. Pullback Scanner
    register_tool(
        name="mq_scan_pullback",
        description="Find tight-risk pullback candidates. Returns stocks with defined stop and 2:1 reward/risk. method=all runs RSI2, EMA20, SMA50, Surf, SEPA, Qull.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "method": {
                    "type": "string",
                    "default": "all",
                    "description": "Scan method: rsi2, ema20, sma50, surf, sepa, qull, all",
                },
                "rs_rank_min": {
                    "type": "integer",
                    "default": 50,
                    "description": "Minimum RS rank",
                },
            },
            "required": ["universe"],
        },
        handler=scan_pullback,
    )
    
    # 9. SMA50 Trend Following
    register_tool(
        name="mq_scan_sma50",
        description="Find SMA50 trend-following candidates. Returns stocks pulling back to SMA50 in established uptrends. sma50_trend_period=50, sma200_trend_period=200.",
        input_schema={
            "type": "object",
            "properties": {
                "universe": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols to scan",
                },
                "sma50_trend_period": {
                    "type": "integer",
                    "default": 50,
                    "description": "SMA50 period",
                },
                "max_pullback_pct": {
                    "type": "number",
                    "default": 5.0,
                    "description": "Max % pullback from high",
                },
            },
            "required": ["universe"],
        },
        handler=scan_sma50,
    )
    
    # 10. Market Regime
    register_tool(
        name="mq_market_regime",
        description="Get SPY/QQQ market health context. Returns regime recommendation (TRADE/CAUTION/AVOID) with SMA200 slope. No arguments required.",
        input_schema={
            "type": "object",
            "properties": {},
        },
        handler=get_market_regime,
    )
    
    log.info(f"Registered {len(TOOL_REGISTRY)} tools")


# =============================================================================
# JSON-RPC Handlers
# =============================================================================

def json_response(result: Any = None, error: dict | None = None, request_id: Any = 1) -> str:
    """Build JSON-RPC 2.0 response."""
    response = {
        "jsonrpc": "2.0",
        "id": request_id,
    }
    if error:
        response["error"] = error
    else:
        response["result"] = result
    return json.dumps(response)


def error_response(code: int, message: str, request_id: Any = 1) -> str:
    """Build JSON-RPC 2.0 error response."""
    return json_response(error={"code": code, "message": message}, request_id=request_id)


def handle_initialize(params: dict, request_id: Any) -> str:
    """Handle initialize request."""
    log.info("Handling initialize request")
    
    # Validate protocol version
    client_version = params.get("protocolVersion", "")
    if client_version != MCP_VERSION:
        log.warning(f"Client protocol version mismatch: {client_version} vs {MCP_VERSION}")
    
    result = {
        "protocolVersion": MCP_VERSION,
        "capabilities": {
            "tools": {},
        },
        "serverInfo": SERVER_INFO,
    }
    
    log.info("Initialize complete")
    return json_response(result=result, request_id=request_id)


def handle_tools_list(request_id: Any) -> str:
    """Handle tools/list request."""
    log.info("Handling tools/list request")
    
    # Strip internal _handler from tool definitions
    tools = []
    for tool in TOOL_REGISTRY.values():
        tool_def = {k: v for k, v in tool.items() if not k.startswith("_")}
        tools.append(tool_def)
    
    log.info(f"Returning {len(tools)} tools")
    
    return json_response(result={"tools": tools}, request_id=request_id)


def handle_tools_call(params: dict, request_id: Any) -> str:
    """Handle tools/call request."""
    tool_name = params.get("name", "")
    arguments = params.get("arguments", {})
    
    log.info(f"Handling tools/call for '{tool_name}'")
    
    # Check if tool exists
    if tool_name not in TOOL_REGISTRY:
        log.error(f"Tool not found: {tool_name}")
        return error_response(
            code=-32602,
            message=f"Tool not found: {tool_name}",
            request_id=request_id,
        )
    
    # Get handler function
    tool_info = TOOL_REGISTRY[tool_name]
    handler = tool_info.get("_handler")
    
    if not handler:
        log.error(f"No handler registered for tool: {tool_name}")
        return error_response(
            code=-32603,
            message=f"No handler for tool: {tool_name}",
            request_id=request_id,
        )
    
    # Call handler
    try:
        result = handler(arguments)
        log.info(f"Tool '{tool_name}' returned {len(result) if isinstance(result, list) else 'result'}")
        # Wrap result in MCP content format
        import json
        wrapped_result = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(result) if not isinstance(result, str) else result
                }
            ]
        }
        return json_response(result=wrapped_result, request_id=request_id)
    except Exception as e:
        log.exception(f"Tool '{tool_name}' raised exception: {e}")
        return error_response(
            code=-32603,
            message=f"Internal error: {str(e)}",
            request_id=request_id,
        )


def handle_request(request: dict) -> str | None:
    """Route JSON-RPC request to handler. Returns None for notifications."""
    method = request.get("method", "")
    params = request.get("params", {})
    request_id = request.get("id")
    
    log.info(f"Received method: {method}")
    
    # Handle notifications (no response required)
    if method == "notifications/initialized":
        log.debug("Received initialized notification")
        return None
    
    # Requests without ID are notifications - skip response
    if request_id is None:
        log.debug(f"Notification without ID: {method}")
        return None
    
    if method == "initialize":
        return handle_initialize(params, request_id)
    elif method == "tools/list":
        return handle_tools_list(request_id)
    elif method == "tools/call":
        return handle_tools_call(params, request_id)
    else:
        log.error(f"Unknown method: {method}")
        return error_response(
            code=-32601,
            message=f"Method not found: {method}",
            request_id=request_id,
        )


def process_line(line: str) -> str | None:
    """Process single JSON-RPC request line."""
    line = line.strip()
    if not line:
        return None
    
    try:
        request = json.loads(line)
    except json.JSONDecodeError as e:
        log.error(f"Invalid JSON: {e}")
        return error_response(code=-32700, message="Parse error")
    
    # Validate JSON-RPC 2.0
    if request.get("jsonrpc") != "2.0":
        log.error(f"Invalid protocol version: {request.get('jsonrpc')}")
        return error_response(code=-32600, message="Invalid Request")
    
    return handle_request(request)


def run_stdio_loop():
    """Run STDIO transport loop."""
    log.info("MCP handler started — listening on STDIO")
    
    for line in sys.stdin:
        try:
            response = process_line(line)
            if response:
                print(response, flush=True)
        except Exception as e:
            log.exception(f"Error processing request: {e}")
            error_resp = error_response(code=-32603, message=f"Internal error: {str(e)}")
            print(error_resp, flush=True)


def register_tool(name: str, description: str, input_schema: dict, handler):
    """Register a tool in the registry."""
    TOOL_REGISTRY[name] = {
        "name": name,
        "description": description,
        "inputSchema": input_schema,
        "_handler": handler,
    }
    log.info(f"Registered tool: {name}")


def main():
    """Entry point for python src/mcp_handler.py."""
    # Register all tools before starting
    register_tools()
    
    log.info("Starting MCP handler")
    run_stdio_loop()


if __name__ == "__main__":
    main()
