"""Run graphify with its 'kimi' backend pointed at a local dragoman proxy.

This is the original use case dragoman was built for: graphify's semantic
extraction expects an OpenAI-shaped HTTP API, but you don't want to pay
for Moonshot's hosted Kimi. This script monkey-patches graphify's
backend table before graphify imports anything else, so all LLM calls
are routed to the local proxy without editing the installed package.

Prerequisite:
    Start dragoman in another terminal pointed at the kimi CLI:
        python server.py
    (Or set DRAGOMAN_CLI_BIN if 'kimi' isn't on PATH.)

Usage:
    python examples/graphify.py extract /path/to/corpus --backend kimi
    python examples/graphify.py extract /path/to/corpus

Anything graphify's CLI accepts works here.
"""

import os
import sys

PROXY_URL = os.environ.get("DRAGOMAN_PROXY_URL", "http://127.0.0.1:8765/v1")

# Tell graphify it has a Moonshot key. The proxy ignores the value.
os.environ.setdefault("MOONSHOT_API_KEY", "local-stub")

# Patch BACKENDS *before* graphify.__main__ runs so all downstream
# code sees the local proxy URL.
import graphify.llm as _llm  # noqa: E402
_llm.BACKENDS["kimi"]["base_url"] = PROXY_URL
print(f"[dragoman/graphify] routed kimi backend -> {PROXY_URL}", file=sys.stderr)

# Hand off to graphify's CLI. graphify ships __main__.py as a script
# (no main() func) so we use runpy to execute it the same way `python -m
# graphify` would. graphify.llm is already in sys.modules with the
# patched base_url, so downstream imports see the proxy URL.
import runpy  # noqa: E402

if __name__ == "__main__":
    runpy.run_module("graphify", run_name="__main__")
