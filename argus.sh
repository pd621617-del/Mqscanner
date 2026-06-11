#!/bin/bash
# Argus One-Shot Autonomous Pipeline
# Usage: argus.sh engage [--skip-prescreen] [--skip-llm]

PROJECT_DIR="/home/hermes/projects/mq-scanner"
cd "$PROJECT_DIR"
source .venv/bin/activate

if [ "$1" != "engage" ]; then
    echo "Usage: argus.sh engage [--skip-prescreen] [--skip-llm]"
    exit 1
fi

SKIP_PRESCREEN=0
SKIP_LLM=0
for arg in "$@"; do
    [ "$arg" = "--skip-prescreen" ] && SKIP_PRESCREEN=1
    [ "$arg" = "--skip-llm"      ] && SKIP_LLM=1
done

# STEP 1: Universe prescreening (non-critical)
if [ "$SKIP_PRESCREEN" -eq 0 ]; then
    echo ""
    echo "STEP 1: Universe Prescreening..."
    python prescreen_mcp.py || {
        echo "  [WARN] Prescreen failed — using existing universe file. Continuing."
    }
else
    echo "STEP 1: Prescreen skipped (--skip-prescreen)"
fi

# STEP 2: OHLCV cache refresh (critical — abort on failure)
echo ""
echo "STEP 2: OHLCV cache refresh..."
python refresh.py || { echo "[ERROR] refresh.py failed. Aborting."; exit 1; }

# STEP 3: Fundamentals refresh (non-critical — 5-day TTL)
echo ""
echo "STEP 3: Fundamentals refresh..."
python refresh_fundamentals.py || {
    echo "  [WARN] Fundamentals refresh failed — using cached data. Continuing."
}

# STEP 4: Technical scans (critical)
echo ""
echo "STEP 4: Technical scans..."
python scan.py all --export-csv --write-diagnostics || {
    echo "[ERROR] scan.py failed. Aborting."; exit 1;
}

# STEP 5: LLM review (non-critical)
if [ "$SKIP_LLM" -eq 0 ]; then
    echo ""
    echo "STEP 5: LLM review (Nematron)..."
    python llm_review.py || {
        echo "  [WARN] LLM review failed — scan outputs are still valid."
    }
else
    echo "STEP 5: LLM review skipped (--skip-llm)"
fi

echo ""
echo "=================================================================="
echo "  Argus complete. Reports on Desktop/Scan outputs."
echo "=================================================================="