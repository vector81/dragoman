"""dragoman - make any CLI speak OpenAI-compatible HTTP.

Receives chat-completion requests on /v1/chat/completions, flattens the
messages array into a single prompt, pipes it to the wrapped CLI over
stdin, and returns the CLI's stdout wrapped in OpenAI completion JSON.

Run:
    python server.py

Configuration (all optional, env vars):
    DRAGOMAN_CLI_BIN     path to the CLI binary to wrap.
                         Default: 'kimi' on PATH (or kimi.exe on Windows).
    DRAGOMAN_CLI_ARGS    space-separated args passed to the CLI.
                         Default: '--quiet' (Kimi Code's print mode).
    DRAGOMAN_PORT        port to bind. Default: 8765.
    DRAGOMAN_TIMEOUT     subprocess timeout in seconds. Default: 600.
    DRAGOMAN_STRIP_AFTER if set, output is truncated at the first
                         occurrence of this string. Default:
                         'To resume this session:' (a Kimi footer).
                         Set to '' to disable.
    DRAGOMAN_DEFAULT_MODEL  model name returned to the client when the
                         request omits one. Default: 'cli'.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer


def _default_cli_bin():
    # 'kimi' (or 'kimi.exe') on PATH if available, else just 'kimi' as a
    # placeholder so the user gets a clear error pointing at the env var.
    found = shutil.which("kimi") or shutil.which("kimi.exe")
    return found or "kimi"


CLI_BIN = os.environ.get("DRAGOMAN_CLI_BIN") or _default_cli_bin()
CLI_ARGS = os.environ.get("DRAGOMAN_CLI_ARGS", "--quiet").split()
PORT = int(os.environ.get("DRAGOMAN_PORT", "8765"))
TIMEOUT_SEC = int(os.environ.get("DRAGOMAN_TIMEOUT", "600"))
STRIP_AFTER = os.environ.get("DRAGOMAN_STRIP_AFTER", "To resume this session:")
DEFAULT_MODEL = os.environ.get("DRAGOMAN_DEFAULT_MODEL", "cli")


def _build_prompt(messages):
    """Flatten an OpenAI chat array into a single prompt string.

    Most CLI tools take one prompt. Roles are tagged so the model can
    distinguish system instructions from user content.
    """
    parts = []
    for m in messages:
        role = m.get("role", "user").upper()
        content = m.get("content", "")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        parts.append(f"<<{role}>>\n{content}")
    return "\n\n".join(parts)


def _strip_footer(text):
    """Remove a CLI-specific trailing footer (e.g. Kimi's resume marker)."""
    if STRIP_AFTER and STRIP_AFTER in text:
        text = text.split(STRIP_AFTER, 1)[0]
    return text.strip()


def _call_cli(prompt):
    """Spawn the wrapped CLI and pipe the prompt over stdin.

    Stdin avoids two problems with passing the prompt as an argv arg:
      1. Windows argv length cap (~32k chars) - large batches blow it.
      2. NUL byte in argv raises ValueError before the CLI even starts;
         text decoded with errors='replace' from binaries can keep
         literal \\x00 codepoints.
    NULs are stripped as a belt-and-braces safety net.
    """
    safe_prompt = prompt.replace("\x00", "")
    proc = subprocess.run(
        [CLI_BIN, *CLI_ARGS],
        input=safe_prompt,
        capture_output=True,
        timeout=TIMEOUT_SEC,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"CLI exited {proc.returncode}: {proc.stderr[:500] or proc.stdout[:500]}"
        )
    return _strip_footer(proc.stdout)


def _approx_tokens(s):
    return max(1, len(s) // 4)


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, body):
        out = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_POST(self):
        if self.path not in ("/v1/chat/completions", "/chat/completions"):
            self._json(404, {"error": {"message": f"Unknown path: {self.path}"}})
            return

        length = int(self.headers.get("content-length", 0))
        try:
            body = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as exc:
            self._json(400, {"error": {"message": f"Bad JSON: {exc}"}})
            return

        messages = body.get("messages", [])
        prompt = _build_prompt(messages)
        model = body.get("model", DEFAULT_MODEL)

        started = time.time()
        sys.stderr.write(f"[dragoman] -> {len(prompt)} chars, model={model}\n")
        try:
            content = _call_cli(prompt)
        except subprocess.TimeoutExpired:
            self._json(504, {"error": {"message": "CLI timed out"}})
            return
        except Exception as exc:
            self._json(500, {"error": {"message": str(exc)}})
            return
        elapsed = time.time() - started
        sys.stderr.write(f"[dragoman] <- {len(content)} chars in {elapsed:.1f}s\n")

        self._json(200, {
            "id": "chatcmpl-" + uuid.uuid4().hex[:24],
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }],
            "usage": {
                "prompt_tokens": _approx_tokens(prompt),
                "completion_tokens": _approx_tokens(content),
                "total_tokens": _approx_tokens(prompt) + _approx_tokens(content),
            },
        })

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"ok": True, "cli_bin": CLI_BIN, "cli_args": CLI_ARGS})
            return
        self._json(404, {"error": {"message": f"Unknown path: {self.path}"}})

    def log_message(self, fmt, *args):
        return  # silence default access log; we print our own


def main():
    addr = ("127.0.0.1", PORT)
    print(f"dragoman listening on http://{addr[0]}:{addr[1]}")
    print(f"  /v1/chat/completions  (OpenAI-compat)")
    print(f"  /health")
    print(f"  driving: {CLI_BIN} {' '.join(CLI_ARGS)}")
    HTTPServer(addr, Handler).serve_forever()


if __name__ == "__main__":
    main()
