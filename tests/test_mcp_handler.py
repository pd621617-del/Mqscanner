"""Test MCP handler integration — Phase 4.

Tests JSON-RPC flow, tool registration, service layer, and cache-only mode.
"""
import json
import subprocess
import sys
import os

# Set PYTHONPATH for subprocess
ENV = os.environ.copy()
ENV["PYTHONPATH"] = "/home/hermes/projects/mq-scanner:/home/hermes/projects/pullback-scanner"

HANDLER_CMD = [sys.executable, "src/mcp_handler.py"]
HANDLER_CWD = "/home/hermes/projects/mq-scanner"


def send_request(request: dict) -> dict:
    """Send request to handler, return parsed response."""
    proc = subprocess.Popen(
        HANDLER_CMD,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=ENV,
        cwd=HANDLER_CWD,
    )
    stdout, stderr = proc.communicate(input=json.dumps(request) + "\n", timeout=30)
    if not stdout.strip():
        raise RuntimeError(f"No response from handler. stderr: {stderr}")
    return json.loads(stdout.strip())


def test_initialize():
    """Test initialize request/response."""
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 1
    assert "result" in response
    
    result = response["result"]
    assert result.get("protocolVersion") == "2024-11-05"
    assert "capabilities" in result
    assert "tools" in result["capabilities"]
    assert "serverInfo" in result
    assert result["serverInfo"]["name"] == "mq-scanner"
    
    print("✓ test_initialize passed")


def test_tools_list():
    """Test tools/list returns 10 tools."""
    request = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 2
    assert "result" in response
    
    tools = response["result"].get("tools", [])
    assert isinstance(tools, list)
    assert len(tools) == 10, f"Expected 10 tools, got {len(tools)}"
    
    # Verify each tool has required fields
    for tool in tools:
        assert "name" in tool, f"Tool missing name: {tool}"
        assert "description" in tool, f"Tool missing description: {tool}"
        assert "inputSchema" in tool, f"Tool missing inputSchema: {tool}"
        
        # Verify description starts with actionable verb (no markdown)
        desc = tool["description"]
        assert not desc.startswith("This tool"), f"Tool description starts with 'This tool': {tool['name']}"
        assert "**" not in desc, f"Tool description has markdown bold: {tool['name']}"
        assert "#" not in desc, f"Tool description has markdown header: {tool['name']}"
    
    # Verify expected tool names
    tool_names = [t["name"] for t in tools]
    expected = [
        "mq_universe_discover",
        "mq_lookup_symbols",
        "mq_scan_surf",
        "mq_scan_qull_ep",
        "mq_scan_qull_parabolic",
        "mq_scan_qull_breakout",
        "mq_scan_minervini",
        "mq_scan_pullback",
        "mq_scan_sma50",
        "mq_market_regime",
    ]
    for name in expected:
        assert name in tool_names, f"Missing tool: {name}"
    
    print(f"✓ test_tools_list passed ({len(tools)} tools)")


def test_tools_call_surf():
    """Test tools/call for mq_scan_surf with empty universe."""
    request = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "mq_scan_surf",
            "arguments": {"universe": []},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 3
    assert "result" in response
    
    # Empty universe returns empty list
    result = response["result"]
    assert isinstance(result, list)
    assert len(result) == 0
    
    print("✓ test_tools_call_surf passed (empty universe)")


def test_tools_call_market_regime():
    """Test tools/call for mq_market_regime."""
    request = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "mq_market_regime",
            "arguments": {},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 4
    assert "result" in response
    
    result = response["result"]
    assert isinstance(result, dict)
    assert "regime" in result or "recommendation" in result or "error" in result
    
    print("✓ test_tools_call_market_regime passed")


def test_tools_call_not_found():
    """Test tools/call for non-existent tool."""
    request = {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "nonexistent_tool",
            "arguments": {},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 5
    assert "error" in response
    assert response["error"]["code"] == -32602  # Invalid params
    
    print("✓ test_tools_call_not_found passed")


def test_invalid_method():
    """Test error handling for unknown method."""
    request = {
        "jsonrpc": "2.0",
        "id": 6,
        "method": "unknown/method",
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 6
    assert "error" in response
    assert response["error"]["code"] == -32601
    
    print("✓ test_invalid_method passed")


def test_invalid_json():
    """Test error handling for malformed JSON."""
    proc = subprocess.Popen(
        HANDLER_CMD,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=ENV,
        cwd=HANDLER_CWD,
    )
    
    stdout, stderr = proc.communicate(input="not valid json\n", timeout=10)
    response = json.loads(stdout.strip())
    
    assert response.get("jsonrpc") == "2.0"
    assert "error" in response
    assert response["error"]["code"] == -32700  # Parse error
    
    print("✓ test_invalid_json passed")


def test_missing_jsonrpc_version():
    """Test error handling for missing jsonrpc version."""
    request = {
        "id": 8,
        "method": "initialize",
    }
    
    response = send_request(request)
    
    assert response.get("error") is not None
    assert response["error"]["code"] == -32600  # Invalid Request
    
    print("✓ test_missing_jsonrpc_version passed")


def test_description_spec_compliance():
    """Verify tool descriptions follow MCP spec."""
    request = {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}
    response = send_request(request)
    
    tools = response["result"]["tools"]
    
    for tool in tools:
        desc = tool["description"]
        
        # First sentence rule: actionable verb, under 80 chars
        first_sentence = desc.split(".")[0]
        assert len(first_sentence) <= 80, f"First sentence >80 chars for {tool['name']}: {first_sentence}"
        
        # No markdown
        assert "**" not in desc, f"Markdown bold in {tool['name']}"
        assert "#" not in desc, f"Markdown header in {tool['name']}"
        assert "\n" not in desc, f"Newline in description for {tool['name']}"
        
        # Starts with verb (common MCP verbs)
        verbs = ["Discover", "Fetch", "Find", "Get", "Scan", "Return", "Lookup"]
        assert any(desc.startswith(v) for v in verbs), f"Description doesn't start with verb for {tool['name']}: {desc[:50]}"
    
    print("✓ test_description_spec_compliance passed")


def test_tools_call_lookup_symbols():
    """Test tools/call for mq_lookup_symbols with empty symbols."""
    request = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "tools/call",
        "params": {
            "name": "mq_lookup_symbols",
            "arguments": {"symbols": []},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 10
    assert "result" in response
    
    result = response["result"]
    assert isinstance(result, list)
    
    print("✓ test_tools_call_lookup_symbols passed")


def test_tools_call_qull_ep():
    """Test tools/call for mq_scan_qull_ep with empty universe."""
    request = {
        "jsonrpc": "2.0",
        "id": 11,
        "method": "tools/call",
        "params": {
            "name": "mq_scan_qull_ep",
            "arguments": {"universe": []},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 11
    assert "result" in response
    
    result = response["result"]
    assert isinstance(result, list)
    
    print("✓ test_tools_call_qull_ep passed")


def test_tools_call_minervini():
    """Test tools/call for mq_scan_minervini with empty universe."""
    request = {
        "jsonrpc": "2.0",
        "id": 12,
        "method": "tools/call",
        "params": {
            "name": "mq_scan_minervini",
            "arguments": {"universe": []},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 12
    assert "result" in response
    
    result = response["result"]
    assert isinstance(result, list)
    
    print("✓ test_tools_call_minervini passed")


def test_tools_call_pullback():
    """Test tools/call for mq_scan_pullback with empty universe."""
    request = {
        "jsonrpc": "2.0",
        "id": 13,
        "method": "tools/call",
        "params": {
            "name": "mq_scan_pullback",
            "arguments": {"universe": []},
        },
    }
    
    response = send_request(request)
    
    assert response.get("jsonrpc") == "2.0"
    assert response.get("id") == 13
    assert "result" in response
    
    result = response["result"]
    assert isinstance(result, list)
    
    print("✓ test_tools_call_pullback passed")


def test_json_serializable_results():
    """Verify all tool results are JSON-serializable."""
    # Test market_regime (returns dict, not list)
    request = {
        "jsonrpc": "2.0",
        "id": 14,
        "method": "tools/call",
        "params": {
            "name": "mq_market_regime",
            "arguments": {},
        },
    }
    
    response = send_request(request)
    assert "result" in response
    
    # This should not raise
    json.dumps(response["result"])
    
    # Test scan_surf (returns list)
    request = {
        "jsonrpc": "2.0",
        "id": 15,
        "method": "tools/call",
        "params": {
            "name": "mq_scan_surf",
            "arguments": {"universe": []},
        },
    }
    
    response = send_request(request)
    assert "result" in response
    
    # This should not raise
    json.dumps(response["result"])
    
    print("✓ test_json_serializable_results passed")


def test_concurrent_requests():
    """Test multiple requests in sequence (simulates concurrent usage)."""
    requests = [
        {"jsonrpc": "2.0", "id": i, "method": "tools/list"}
        for i in range(16, 21)
    ]
    
    for req in requests:
        response = send_request(req)
        assert response.get("jsonrpc") == "2.0"
        assert response.get("id") == req["id"]
        assert "result" in response
    
    print("✓ test_concurrent_requests passed (5 sequential)")


if __name__ == "__main__":
    print("Running MCP handler integration tests (Phase 4)...\n")
    
    tests = [
        test_initialize,
        test_tools_list,
        test_tools_call_surf,
        test_tools_call_market_regime,
        test_tools_call_not_found,
        test_invalid_method,
        test_invalid_json,
        test_missing_jsonrpc_version,
        test_description_spec_compliance,
        test_tools_call_lookup_symbols,
        test_tools_call_qull_ep,
        test_tools_call_minervini,
        test_tools_call_pullback,
        test_json_serializable_results,
        test_concurrent_requests,
    ]
    
    passed = 0
    failed = 0
    errors = []
    
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"✗ {test.__name__} FAILED: {e}")
            failed += 1
            errors.append((test.__name__, str(e)))
    
    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed")
    
    if failed > 0:
        print("\nFailures:")
        for name, err in errors:
            print(f"  - {name}: {err}")
        sys.exit(1)
    print("All tests passed ✓")
    sys.exit(0)
