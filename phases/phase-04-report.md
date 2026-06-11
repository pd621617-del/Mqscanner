### Phase 4: PASS

**Done:** Integration test suite with 15 tests covering JSON-RPC flow, all 10 tools, spec compliance, and JSON serialization.

**Issues:** None — fixed `timeout` arg placement (belongs in `communicate()`, not `Popen()`).

**Changed files:**
- `tests/test_mcp_handler.py` — 15 integration tests (430 lines)

**Test coverage:**
1. `test_initialize` — Protocol handshake
2. `test_tools_list` — 10 tools registered
3. `test_tools_call_surf` — Empty universe handling
4. `test_tools_call_market_regime` — Dict result type
5. `test_tools_call_not_found` — Error response (-32602)
6. `test_invalid_method` — Error response (-32601)
7. `test_invalid_json` — Parse error (-32700)
8. `test_missing_jsonrpc_version` — Invalid request (-32600)
9. `test_description_spec_compliance` — MCP spec validation
10. `test_tools_call_lookup_symbols` — Empty symbols
11. `test_tools_call_qull_ep` — Empty universe
12. `test_tools_call_minervini` — Empty universe
13. `test_tools_call_pullback` — Empty universe
14. `test_json_serializable_results` — No datetime/pydantic leaks
15. `test_concurrent_requests` — Sequential request handling

**Results:** 15/15 passed (1.64s)

**Next:** Phase 5 — Hermes Registration (MCP server config)
