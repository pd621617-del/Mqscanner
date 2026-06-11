### Phase 3: PASS

**Done:** Wired all 10 tool handlers to real service functions in `src/services.py`. Cache-first architecture with yfinance fallback.

**Issues:** 
- Relative import fix needed for script execution (`try: from .services / except: from services`)
- pullback-scanner path injection for cross-project imports

**Changed files:**
- `src/mcp_handler.py` — Imports service functions, wires to tools (340 lines)
- `src/services.py` — NEW: 10 service functions with cache-first logic (520 lines)

**Service functions implemented:**
1. `discover_universe` — TV MCP band pagination (async)
2. `lookup_symbols` — TV MCP lookup with yfinance fallback
3. `scan_surf` — EMA9/21 pullback (mq-scanner cache)
4. `scan_qull_ep` — Episodic Pivot (mq-scanner cache)
5. `scan_qull_parabolic` — Parabolic Short (mq-scanner cache)
6. `scan_qull_breakout` — Breakout/Flag (mq-scanner cache)
7. `scan_minervini` — SEPA + VCP (mq-scanner cache + fundamentals)
8. `scan_pullback` — Tight-risk pullback (pullback-scanner)
9. `scan_sma50` — SMA50 trend (mq-scanner cache)
10. `get_market_regime` — SPY/QQQ health (mq-scanner)

**Architecture:**
- All services return JSON-serializable results (`_to_serializable` helper)
- Cache-first: SQLite cache_reader → yfinance fallback
- Cross-project: pullback-scanner imported via sys.path injection
- No datetime/pydantic in responses (converted to ISO strings/dicts)

**Tests:** 9/9 passing (4.93s — includes async TV calls in discover_universe)

**Next:** Phase 4 — Integration Test (expand test coverage for service layer)
