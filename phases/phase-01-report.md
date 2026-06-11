### Phase 1: PASS

**Done:** JSON-RPC handler skeleton with STDIO transport, initialize/tools-list/tools-call handlers, 5 passing tests.

**Issues:** None — PYTHONPATH needed for subprocess tests.

**Changed files:**
- `src/mcp_handler.py` — Main handler (180 lines)
- `src/__init__.py` — Package init
- `tests/test_mcp_handler.py` — Integration tests (5 tests)

**Next:** Phase 2 — Tool Registration
