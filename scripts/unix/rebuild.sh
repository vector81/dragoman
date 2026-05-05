#!/usr/bin/env bash
# Example: rebuild a graphify graph using the local dragoman proxy for the
# semantic pass (kimi CLI backend), and graphify's built-in AST pass for code.
#
# Requires:
#   - dragoman proxy running (scripts/unix/start.sh in another terminal)
#   - DRAGOMAN_PROJECT_ROOT set to the repo you want graphified
#     (defaults to current directory if unset)
#   - graphifyy installed: pip install graphifyy
set -euo pipefail

PROJECT_ROOT="${DRAGOMAN_PROJECT_ROOT:-$PWD}"
GRAPHIFY_INPUT="$PROJECT_ROOT/graphify-input"
GRAPHIFY_OUT="$PROJECT_ROOT/graphify-out"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo
echo "=== Step 1/4: health-check proxy at http://127.0.0.1:8765/health ==="
status=$(curl -sS -o /dev/null -w "%{http_code}" http://127.0.0.1:8765/health || echo "000")
if [ "$status" != "200" ]; then
    echo
    echo "ERROR: proxy not reachable (got \"$status\")"
    echo "start scripts/unix/start.sh first"
    exit 1
fi
echo "proxy OK"

echo
echo "=== Step 2/4: AST pass on full tree ==="
python3 -m graphify update "$PROJECT_ROOT"

echo
echo "=== Step 3/4: semantic pass on graphify-input via dragoman ==="
python3 "$HERE/../../examples/graphify.py" extract "$GRAPHIFY_INPUT" --backend kimi

echo
echo "=== Step 4/4: merge code graph + semantic graph ==="
if ! python3 -m graphify merge-graphs "$GRAPHIFY_OUT/graph.json" "$GRAPHIFY_INPUT/graphify-out/graph.json" --out "$GRAPHIFY_OUT/graph.json"; then
    # The Windows version of graphify crashes on a Unicode arrow after the
    # merge has already been written; treat graph.json existence as the
    # success signal.
    if [ -f "$GRAPHIFY_OUT/graph.json" ]; then
        echo "merge wrote graph.json (ignoring print crash)"
    else
        echo "ERROR: merge failed"
        exit 1
    fi
fi

echo
echo "Done. $GRAPHIFY_OUT/graph.json is ready."
