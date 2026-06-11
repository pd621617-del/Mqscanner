# Phase 4: Integration Test

**Goal:** Run handler standalone, verify full JSON-RPC flow.
**Time box:** 60 min

---

## Tasks

- [ ] Create `tests/test_mcp_handler.py` with integration tests
- [ ] Test `initialize` request/response
- [ ] Test `tools/list` returns all 10 tools
- [ ] Test `tools/call` for each scanner tool
- [ ] Test error handling (invalid method, bad params)
- [ ] Test STDIO transport (stdin → handler → stdout)
- [ ] Add test for cache-only mode (no network calls)
- [ ] Run full test suite, verify all pass
- [ ] Fix any serialization or protocol issues found

---

## Done When

1. All integration tests pass
2. Handler runs standalone without Hermes
3. JSON-RPC flow verified end-to-end
4. Error responses follow JSON-RPC 2.0 spec
5. No network calls during cache-only tests

---

## Report Format

```markdown
### Phase 4: [PASS/FAIL]

**Done:** [summary]
**Issues:** [none / what went wrong]
**Changed files:** [list]
**Next:** Phase 5
```

---

## Pitfalls

- Testing only happy path → misses error handling bugs
- Not verifying JSON-RPC id matching → protocol error
- Forgetting to close stdin → hangs in CI
- Testing with network → flaky tests, slow runs

---

## Verification

```bash
# Run test suite
cd /home/hermes/projects/mq-scanner
source .venv/bin/activate
pytest tests/test_mcp_handler.py -v

# Expected output:
# test_initialize ... PASSED
# test_tools_list ... PASSED
# test_scan_surf ... PASSED
# test_scan_qull_ep ... PASSED
# ... (10 tests total)
```
