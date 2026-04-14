#!/usr/bin/env bash
# Kakao Summarizer dev environment startup & health check
# Run at the start of every session: ./scripts/init.sh
set -euo pipefail

cd "$(dirname "$0")/.."
echo "=== Kakao Summarizer Init ==="

# 1. Check Python deps
if ! python -c "import ollama, questionary, rich, markdown" 2>/dev/null; then
    echo "Installing dependencies..."
    pip install -q -r requirements.txt
fi
echo "[ok] dependencies installed"

# 2. Check Ollama reachable (default provider)
if curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "[ok] Ollama running"
else
    echo "WARN: Ollama not reachable — start with: ollama serve"
fi

# 3. Check output dir exists
mkdir -p output
echo "[ok] output/ dir ready"

# 4. Smoke test: import main module
if python -c "import summarize_kakao" 2>/dev/null; then
    echo "[ok] main module imports cleanly"
else
    echo "FAIL: summarize_kakao.py has import errors"
    exit 1
fi

echo "=== Kakao Summarizer ready ==="
