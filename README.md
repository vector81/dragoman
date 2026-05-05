# dragoman

Make any text-streaming CLI tool speak OpenAI-compatible HTTP. Drop in front of any tool that expects an OpenAI API endpoint and serve it from a local CLI instead.

A *dragoman* was a translator-fixer at borders between empires. This one sits between API callers and CLI tools and translates between them.

## Why

You have a working LLM CLI on your machine - one you've already paid for, or that's free to use locally - and you want to point a tool that only speaks OpenAI HTTP at it without burning API credits or forking the tool.

The original use case: [graphify](https://pypi.org/project/graphifyy/)'s `kimi` backend wants to hit `https://api.moonshot.ai/v1`, which is paid. The Kimi Code CLI is already installed and authenticated on the box. dragoman bridges the two: graphify thinks it's calling Moonshot, the proxy actually shells out to `kimi --quiet` and returns the response wrapped in OpenAI completion JSON. Cost: $0.

The trick generalizes. Any CLI that takes a prompt on stdin and prints a response on stdout can be exposed as an OpenAI endpoint by setting two env vars.

## How it works

HTTP server listens on `127.0.0.1:8765`. On `POST /v1/chat/completions`, it flattens the OpenAI `messages` array into a single tagged prompt, pipes it to the configured CLI over stdin, captures stdout, and returns it inside an OpenAI `chat.completion` envelope. `GET /health` confirms which CLI is wired up.

No streaming - the whole CLI invocation runs to completion before any response is sent. ~150 lines of stdlib Python, no runtime dependencies.

## Install

Python 3.10+ is the only requirement. The server uses stdlib only.

```
git clone https://github.com/vector81/dragoman.git
cd dragoman
pip install -r requirements.txt   # no-op; here for convention
```

The example in `examples/graphify.py` requires `graphifyy` if you want to run it: `pip install graphifyy`.

## Usage

### Kimi (the original use case)

Install [Kimi Code CLI](https://github.com/MoonshotAI/kimi-cli) and log in, then verify it works non-interactively:

```
kimi --quiet -p "Reply with: PONG"
```

Start dragoman:

```
# Linux/Mac
./scripts/unix/start.sh

# Windows
scripts\windows\start.bat
```

You should see:

```
dragoman listening on http://127.0.0.1:8765
  /v1/chat/completions  (OpenAI-compat)
  /health
  driving: kimi --quiet
```

Verify in another terminal:

```
curl http://127.0.0.1:8765/health
```

Then point any OpenAI client at `http://127.0.0.1:8765/v1`:

```python
from openai import OpenAI
c = OpenAI(api_key="any", base_url="http://127.0.0.1:8765/v1")
r = c.chat.completions.create(
    model="kimi-k2.6",
    messages=[{"role": "user", "content": "Hello"}],
)
print(r.choices[0].message.content)
```

### Wrapping a different CLI

Two env vars cover most CLIs:

| Var | Purpose | Example |
|---|---|---|
| `DRAGOMAN_CLI_BIN` | Path to the binary | `/usr/local/bin/llm` |
| `DRAGOMAN_CLI_ARGS` | Args passed before the prompt arrives on stdin | `chat --model gpt-4o-mini` |

Other knobs:

| Var | Default | Purpose |
|---|---|---|
| `DRAGOMAN_PORT` | `8765` | Bind port |
| `DRAGOMAN_TIMEOUT` | `600` | Subprocess timeout (seconds) |
| `DRAGOMAN_STRIP_AFTER` | `To resume this session:` | Truncate output at this string. Set to empty to disable. |
| `DRAGOMAN_DEFAULT_MODEL` | `cli` | Model name returned in the response when the request omits one |

Example (wrapping [Simon Willison's `llm`](https://github.com/simonw/llm)):

```
DRAGOMAN_CLI_BIN=llm \
DRAGOMAN_CLI_ARGS="-m gpt-4o-mini" \
DRAGOMAN_STRIP_AFTER= \
python server.py
```

The CLI you wrap must:
- Read prompts from stdin (or accept them; dragoman pipes the prompt over stdin).
- Print the model's response to stdout. Anything on stderr is treated as diagnostic noise unless the process exits non-zero.
- Exit `0` on success.

## Examples

[`examples/graphify.py`](examples/graphify.py) - run graphify with its `kimi` backend monkey-patched to point at a local dragoman. Documented at the top of the file. The Windows + Unix scripts under `scripts/` show how to drive a full graphify rebuild (AST pass + semantic pass + merge) using dragoman as the LLM transport.

## Limitations

- **No streaming.** The wrapped CLI runs to completion before any HTTP response is sent. If your client expects SSE streaming, it will hang until the CLI finishes.
- **Latency = CLI startup + inference.** Every request spawns a fresh subprocess. For Kimi that's ~5-15s per call. Fine for batch jobs, painful for interactive chat.
- **Not production-grade.** Single-threaded `http.server`, no auth, no concurrency. Bind to localhost only.
- **One prompt in, one response out.** The OpenAI `messages` array is flattened into a single tagged string with `<<ROLE>>` separators. Tools that rely on tool-calling, function-calling, or strict role parsing won't work.
- **CLI must be non-interactive.** No prompts, no TTY tricks, no pagers.

## License

MIT. See [LICENSE](LICENSE).
