#!/usr/bin/env bash
# Wrapper script for mq-scanner MCP handler
# Ensures correct working directory and PYTHONPATH
cd /home/hermes/projects/mq-scanner
export PYTHONPATH=/home/hermes/projects/mq-scanner:/home/hermes/projects/pullback-scanner
exec python src/mcp_handler.py "$@"
