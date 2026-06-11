#!/usr/bin/env python3
"""MCP Handler launcher — ensures correct cwd and path for Hermes MCP."""
import os
import sys
import subprocess

# Project root
PROJECT_ROOT = "/home/hermes/projects/mq-scanner"

# Set environment
os.environ["PYTHONPATH"] = f"{PROJECT_ROOT}:/home/hermes/projects/pullback-scanner"
os.chdir(PROJECT_ROOT)

# Execute handler
handler_path = os.path.join(PROJECT_ROOT, "src", "mcp_handler.py")
os.execv(sys.executable, [sys.executable, handler_path] + sys.argv[1:])
