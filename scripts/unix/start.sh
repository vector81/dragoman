#!/usr/bin/env bash
# Start the dragoman proxy. Leave this terminal open.
# Configure the wrapped CLI via DRAGOMAN_CLI_BIN / DRAGOMAN_CLI_ARGS env vars.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/../../server.py"
