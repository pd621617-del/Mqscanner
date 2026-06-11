# Phase 3: Service Layer

**Goal:** Wire MCP handlers to existing scanner service functions.
**Time box:** 90 min

---

## Tasks

- [ ] Create `src/services.py` with service functions:
  - [ ] `discover_universe(bands: list[dict]) -> list[str]`
  - [ ] `lookup_symbols(symbols: list[str], columns: list[str]) -> list[dict]`
  - [ ] `scan_surf(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_qull_ep(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_qull_parabolic(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_qull_breakout(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_minervini(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_pullback(universe: list[str], config: dict) -> list[dict]`
  - [ ] `scan_sma50(universe: list[str], config: dict) -> list[dict]`
  - [ ] `get_market_regime() -> dict`
- [ ] Each service function:
  - Loads cache from SQLite (no yfinance calls in handler)
  - Returns list of dicts (JSON-serializable)
  - Handles errors gracefully (returns error dict, doesn't raise)
- [ ] Update `src/mcp_handler.py` to import and call service functions
- [ ] Add param validation before calling services
- [ ] Add result formatting (ensure JSON-serializable output)
- [ ] Handle cache miss gracefully (return empty list + warning)

---

## Done When

1. All 10 tools call real scanner functions (no stubs)
2. Results are JSON-serializable (no datetime, no pydantic models)
3. Cache reads work (no yfinance calls during scan)
4. Error handling returns structured error responses
5. Review checkpoint passed (Phase 1-3 review)

---

## Report Format

```markdown
### Phase 3: [PASS/FAIL]

**Done:** [summary]
**Issues:** [none / what went wrong]
**Changed files:** [list]
**Next:** Phase 4 (after review approval)
```

---

## Pitfalls

- Returning pydantic models directly → JSON serialization fails
- Not handling missing cache → crashes on first run
- Calling yfinance in handler → blocks async flow, token waste
- Raising exceptions → breaks JSON-RPC error handling
- Not converting datetime to ISO strings → JSON encode error

---

## Verification

```bash
# Test tools/call for one scanner
echo '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"mq_scan_surf","arguments":{"universe":["AAPL","MSFT"],"config":{}}}}' | python -m mq_scanner.src.mcp_handler

# Verify:
# - Returns result with list of dicts
# - Each dict has ticker, price, score, etc.
# - No serialization errors
# - Cache hit (no yfinance network calls)
```

---

## Review Checklist (Phases 1-3)

- [ ] JSON-RPC protocol correct (version, id, result/error)
- [ ] All 10 tools registered with spec-compliant descriptions
- [ ] Service functions return JSON-serializable results
- [ ] No orphan files (debug scripts, backups)
- [ ] Code clean (no scope creep beyond phase definitions)
