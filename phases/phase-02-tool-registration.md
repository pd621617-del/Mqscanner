# Phase 2: Tool Registration

**Goal:** Register all scanner tools with MCP spec-compliant descriptions.
**Time box:** 90 min

---

## Tasks

- [ ] Define tool registry in `src/mcp_handler.py` (dict of tool_name → handler function)
- [ ] Implement tool descriptions per MCP-Tool-Description-Specification.md
- [ ] Register tools:
  - [ ] `mq_universe_discover` — Discover US stocks by market-cap bands
  - [ ] `mq_lookup_symbols` — Fetch data for specific symbols
  - [ ] `mq_scan_surf` — EMA9/21 pullback scanner
  - [ ] `mq_scan_qull_ep` — Qullamaggie Episodic Pivot
  - [ ] `mq_scan_qull_parabolic` — Qullamaggie Parabolic Short
  - [ ] `mq_scan_qull_breakout` — Qullamaggie Breakout/Flag
  - [ ] `mq_scan_minervini` — Minervini SEPA + VCP
  - [ ] `mq_scan_pullback` — Tight-risk pullback
  - [ ] `mq_scan_sma50` — SMA50 trend following
  - [ ] `mq_market_regime` — SPY/QQQ market health
- [ ] Each tool has:
  - First sentence: actionable verb, under 80 chars
  - Inline modes (no markdown subheadings)
  - Critical notes (dry_run default, destructive flags)
  - No schema redundancy (types, required not restated)
- [ ] Update `tools/list` handler to return registered tools
- [ ] Add `tools/call` routing to registered handlers

---

## Done When

1. `tools/list` returns 10 tools with spec-compliant descriptions
2. Each description passes scan test (first 80 chars decisive)
3. Each description passes disambiguation test (similar tools differentiated)
4. No markdown formatting in any description
5. Priority prefixes applied where needed (none expected — no mandatory/dangerous tools)

---

## Report Format

```markdown
### Phase 2: [PASS/FAIL]

**Done:** [summary]
**Issues:** [none / what went wrong]
**Changed files:** [list]
**Next:** Phase 3
```

---

## Pitfalls

- Restating param types in descriptions → token waste
- Using markdown bold/headers in descriptions → spec violation
- Vague first sentences → agent can't choose right tool
- Missing inline mode descriptions → agent doesn't know options

---

## Verification

```bash
# Send tools/list request
echo '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python -m mq_scanner.src.mcp_handler

# Verify:
# - 10 tools returned
# - Each has name, description, inputSchema
# - Descriptions start with actionable verbs
# - No **bold** or # headers in descriptions
```
