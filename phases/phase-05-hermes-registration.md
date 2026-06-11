# Phase 5: Hermes Registration

**Goal:** Register handler as MCP server in Hermes config.
**Time box:** 45 min

---

## Tasks

- [ ] Add MCP server entry to `~/.hermes/config.yaml`
- [ ] Configure STDIO transport (command: `python -m mq_scanner.src.mcp_handler`)
- [ ] Set working directory to `/home/hermes/projects/mq-scanner`
- [ ] Add environment variables (PYTHONPATH, cache paths)
- [ ] Test server discovery via `hermes mcp list`
- [ ] Test tool discovery via `hermes mcp tools mq-scanner`
- [ ] Test one tool call via Hermes CLI
- [ ] Verify tools appear in agent session
- [ ] Document registration in README.md

---

## Done When

1. `hermes mcp list` shows `mq-scanner` server
2. `hermes mcp tools mq-scanner` lists all 10 tools
3. Agent can call tools via MCP protocol
4. No subprocess spawning (direct Python calls)
5. README.md updated with registration steps

---

## Report Format

```markdown
### Phase 5: [PASS/FAIL]

**Done:** [summary]
**Issues:** [none / what went wrong]
**Changed files:** [list]
**Next:** Final report + cleanup
```

---

## Pitfalls

- Wrong working directory → imports fail
- Missing PYTHONPATH → can't find mq-scanner modules
- Not activating venv → missing dependencies
- Forgetting to restart Hermes → config not reloaded
- Hardcoding paths → breaks on different machines

---

## Verification

```bash
# List MCP servers
hermes mcp list

# Expected: mq-scanner in list

# List tools
hermes mcp tools mq-scanner

# Expected: 10 tools with descriptions

# Test one tool call
hermes mcp call mq-scanner mq_market_regime

# Expected: JSON response with regime data
```

---

## Final Report (All Phases)

```markdown
## MCP Handler Build — Complete

**Phases passed:** 5/5
**Tools exposed:** 10
**Changed files:** [list all]
**Pending:** [none / follow-up items]

### Verification Summary

- [ ] JSON-RPC protocol correct
- [ ] All tools registered with spec descriptions
- [ ] Service functions return valid results
- [ ] Integration tests pass
- [ ] Hermes registration complete
- [ ] No orphan files
- [ ] README updated
```
