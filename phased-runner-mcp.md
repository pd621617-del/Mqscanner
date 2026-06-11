# MCP Handler — Phased Build Plan

**Project:** mq-scanner + pullback-scanner MCP Exposure
**Target:** Hermes Agent MCP Tool Integration
**Date:** 2026-06-08

---

## Objective

Replace raw `mcp` SDK subprocess calls with a JSON-RPC MCP handler that:
1. Receives MCP protocol requests from Hermes
2. Routes to scanner service functions
3. Returns structured JSON responses
4. Works with small models (no verbose exec commands)

---

## Phase Pipeline

| Phase | Name | Goal | Time Box |
|-------|------|------|----------|
| 1 | Protocol + Skeleton | JSON-RPC handler skeleton, MCP protocol parsing | 60 min |
| 2 | Tool Registration | Register all scanner tools with descriptions | 90 min |
| 3 | Service Layer | Wire handlers to existing scanner functions | 90 min |
| 4 | Integration Test | Run handler standalone, verify JSON-RPC flow | 60 min |
| 5 | Hermes Registration | Register as MCP server in Hermes config | 45 min |

---

## Phase Documents

Each phase has its own document:

- `phases/phase-01-protocol-skeleton.md`
- `phases/phase-02-tool-registration.md`
- `phases/phase-03-service-layer.md`
- `phases/phase-04-integration-test.md`
- `phases/phase-05-hermes-registration.md`

---

## Success Criteria

1. Handler receives MCP `initialize`, `tools/list`, `tools/call` requests
2. All scanner methods exposed as MCP tools with spec-compliant descriptions
3. No subprocess spawning — direct Python function calls
4. Small models can call tools without token-wasting exec wrappers
5. Hermes agent can discover and call tools via MCP protocol

---

## Anti-Patterns (Automatic FAIL)

- Spawning Node.js subprocesses for each call
- Restating param schemas in tool descriptions
- Markdown formatting in tool descriptions
- Skipping phase reports
- Orphan debug files in src/

---

## Execution Rules

1. One phase at a time — no skipping
2. Report PASS/FAIL + changed files after each phase
3. Review checkpoint after Phase 3
4. Clean up backups before PASS

---

Split → Execute → Report → Review → Repeat.
