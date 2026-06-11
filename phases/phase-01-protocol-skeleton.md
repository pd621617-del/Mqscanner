# Phase 1: Protocol + Skeleton

**Goal:** Build JSON-RPC handler skeleton that parses MCP protocol requests.
**Time box:** 60 min

---

## Tasks

- [ ] Create `src/mcp_handler.py` with JSON-RPC 2.0 request parser
- [ ] Implement `initialize` request handler (returns server info + capabilities)
- [ ] Implement `tools/list` request handler (returns empty tool list stub)
- [ ] Implement `tools/call` request handler (returns error stub)
- [ ] Add STDIO transport layer (read from stdin, write to stdout)
- [ ] Add logging to stderr (not stdout — breaks JSON-RPC)
- [ ] Create `src/__init__.py` for package structure
- [ ] Write minimal test: send `initialize` request, verify response

---

## Done When

1. Handler starts via `python -m mq_scanner.src.mcp_handler`
2. Sends valid `initialize` response with JSON-RPC 2.0 protocol version
3. Logs "MCP handler started" to stderr on launch
4. Test script verifies request/response round-trip
5. No markdown in tool descriptions (none yet — stub list)

---

## Report Format

```markdown
### Phase 1: [PASS/FAIL]

**Done:** [summary]
**Issues:** [none / what went wrong]
**Changed files:** [list]
**Next:** Phase 2
```

---

## Pitfalls

- Printing debug info to stdout → breaks JSON-RPC parsing
- Forgetting `jsonrpc: "2.0"` in responses → protocol error
- Blocking stdin read without timeout → hangs on bad input
- Not handling malformed JSON → crashes on invalid requests

---

## Verification

```bash
# Start handler in background
python -m mq_scanner.src.mcp_handler &

# Send initialize request
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}' | python -m mq_scanner.src.mcp_handler

# Verify response has:
# - jsonrpc: "2.0"
# - id: 1
# - result.capabilities.tools
```
