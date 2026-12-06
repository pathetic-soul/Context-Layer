# context-layer

`ctxd` is a memory and context layer shared by local models (Ollama, Hermes, OpenClaw) and cloud agents (Claude, Codex, ChatGPT, Cursor, Gemini).

Status: work in progress, built over 30 days. **Days 1 to 8 are done; Day 9 (memory injection) is next.**

| Day | What works |
| --- | --- |
| 1 | FastAPI skeleton, `/health`, systemd user service |
| 2 | SQLite in WAL mode, migrations, append-only raw event log |
| 3 | Embeddings (Ollama), Qdrant vectors, FTS5 keyword index, saving memories |
| 4 | Hybrid search (keyword plus vector, reciprocal rank fusion) with tier and scope filters, retrieval log |
| 5 | Context block, `/api/context`, the `ctx` CLI |
| 6 | MCP server at `/mcp` with `context`, `search`, `remember` |
| 7 | Claude Code and Codex connected, fixed 25-question eval, first score 22/25 (88%) |
| 8 | OpenAI-compatible proxy at `/v1`, streaming through to Ollama (no memory yet) |

## Requirements

- Python 3.12 and [`uv`](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com) on `127.0.0.1:11434` with `nomic-embed-text` pulled (`ollama pull nomic-embed-text`)
- [Qdrant](https://qdrant.tech) on `127.0.0.1:6333`, for example in Docker:

```bash
mkdir -p ~/ctx-data/qdrant
docker run -d --name qdrant --restart unless-stopped \
  -p 127.0.0.1:6333:6333 -v ~/ctx-data/qdrant:/qdrant/storage qdrant/qdrant
```

## Run it

```bash
uv sync
uv run uvicorn ctxd.main:app --host 127.0.0.1 --port 8765
curl http://localhost:8765/health   # {"status":"ok"}
```

## API

| Endpoint | What it does |
| --- | --- |
| `GET /health` | Liveness check |
| `POST /api/events` | Appends a raw turn to the append-only `events` log |
| `POST /api/memories` | Saves a memory: SQLite row, FTS5 keyword index and Qdrant vector. `kind` and `tier` are validated (422 on bad values). `tier` defaults to `local_only` |
| `GET /api/search` | Hybrid search. Params: `q` (required), `scopes` (comma list, default `me`), `max_tier` (default `private`), `k` (1 to 50, default 8). Returns memories with a fused `score`. 422 on an unknown tier or empty scopes |
| `/mcp` | MCP server (streamable HTTP) with three tools: `context`, `search`, `remember`. See [The MCP server](#the-mcp-server) |
| `GET /v1/models`, `POST /v1/chat/completions` | OpenAI-compatible proxy to Ollama. Passes the request body through unchanged; `stream: true` relays the server-sent events as they arrive. Returns 502 if Ollama is down. See [The proxy](#the-proxy) |
| `GET /api/context` | The memory block an AI should receive, as plain text. Params: `q`, `scope` (default `me`), `max_tier` (default `private`), `budget` (1 to 4000 tokens, default 600), `core` (default true). Empty body when there is nothing to say. 422 on an unknown tier, empty scope or bad budget |

### How search works

1. The query runs against both FTS5 (keywords) and Qdrant (meaning). Both filter by tier, scope and `status = active` inside the query.
2. The two ranked lists are merged by reciprocal rank fusion: each memory earns `1 / (60 + rank)` per list. Only ranks are used, never raw scores.
3. Each result is checked again against tier, scope and status before it is returned.
4. Every search writes one row to `retrievals` (query, candidates, returned ids, token estimate, latency) and bumps `access_count` on returned memories.

A caller may read its own tier and everything below it: `public` < `private` < `local_only`. For now the caller chooses `max_tier`; per-client keys replace that on Day 15.

```bash
curl -s -G localhost:8765/api/search --data-urlencode "q=which computer do I have"
curl -s -G localhost:8765/api/search --data-urlencode "q=NIMCET" --data-urlencode "max_tier=local_only"
```

The SQLite database lives at `~/ctx-data/ctx.db` (override the folder with `CTX_DATA`).

### The context block

`/api/context` returns what every connector will hand to an AI: a `<memory>` block with the core facts first (active `profile` and `preference` memories in scope `me`), then the search hits for the query. Duplicates appear once, and the block stops when the token budget (about 4 characters per token) is used up. Each memory is collapsed to one line and any `<memory>` tags in its text are removed, so a memory cannot close the block early or forge extra lines.

## The MCP server

Any MCP-capable agent (Claude Code, Codex, Cursor, the Claude app) can connect to `http://localhost:8765/mcp` over streamable HTTP. It exposes exactly three tools. Their descriptions are written as instructions, because the calling AI reads them to decide when to use each tool.

| Tool | Inputs | What it does |
| --- | --- | --- |
| `context` | `query`, `scope` (default `me`) | Returns the `<memory>` block for the query. Meant to be called first in every conversation. Returns `(no saved context)` when there is nothing to say |
| `search` | `query`, `scope` (default `me`), `k` (default 8, clamped to 1 to 50) | Hybrid search. Returns a list of memory texts. A `project:<name>` scope also searches `me` |
| `remember` | `text`, `kind`, `scope` (default `me`) | Saves one durable fact. `kind` is one of `preference`, `profile`, `decision`, `code`, `episode`, `idea`; a bad kind saves nothing. Returns `saved <id>` |

- **Tier is fixed for now.** MCP callers read up to `private` and always write `private`, so `local_only` memories never leave through MCP. Day 15 replaces this with the calling client's key and a secret scanner.
- **Blank scope means `me`.** An empty scope from a careless caller falls back to `me`.
- **Mount order matters.** `main.py` builds the MCP app inside `lifespan` and mounts it at `/` as the very last line, so it only catches paths no route above matched. Moving the mount up makes `/health` and `/api/*` return 404.
- **SDK note.** With mcp 2.x the class is `MCPServer` (it was `FastMCP`), and `stateless_http` and `json_response` are arguments to `streamable_http_app()`. The session manager can only run once per instance, so `lifespan` creates a fresh app on each startup.
- **Host check.** The SDK rejects unknown `Host` headers with 421, so reach it as `localhost` or `127.0.0.1`.

Try it with `curl`:

```bash
H='-H content-type:application/json -H accept:application/json,text/event-stream'
curl -s -X POST localhost:8765/mcp $H \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
curl -s -X POST localhost:8765/mcp $H \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"context","arguments":{"query":"what laptop do I use"}}}'
```

Or use the MCP Inspector: `npx @modelcontextprotocol/inspector`, choose **Streamable HTTP**, URL `http://localhost:8765/mcp`.

## The proxy

Any OpenAI-compatible client can use `http://localhost:8765/v1` as its base URL. `ctxd` forwards the request to Ollama (`http://localhost:11434/v1`) and sends the answer back. Today it is a pure passthrough: no memory is added or saved yet (injection is Day 9, capture is Day 10).

- **Streaming.** With `"stream": true` the proxy yields each upstream line as it arrives (`text/event-stream`, no timeout). Collecting the whole stream first would make the client wait for the full answer and defeat streaming.
- **Timeouts.** Non-streaming calls wait up to 600 s, because Ollama can take 20 s or more to load a model on the first call.
- **Mount order.** `app.include_router(proxy.router)` must come before the `/` MCP mount, or `/v1/*` returns 404.

```bash
curl -N localhost:8765/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"qwen3:4b-instruct","stream":true,"messages":[{"role":"user","content":"Count to five"}]}'
```

Or with the OpenAI library: `OpenAI(base_url="http://localhost:8765/v1", api_key="not-needed-yet")`. A sample is in `scratch/try_proxy.py`.

## Connecting agents

Both agents point at the same URL, `http://localhost:8765/mcp`. These settings live in your home folder, not in this repo.

```bash
# Claude Code (user scope: every project sees it)
claude mcp add --scope user --transport http ctx http://localhost:8765/mcp
claude mcp list        # ctx ... Connected
```

```toml
# Codex: ~/.codex/config.toml
[mcp_servers.ctx]
url = "http://localhost:8765/mcp"
```

Both agents also read an instruction file that tells them to call `context` first and `remember` decisions: `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`. Codex asks for approval before each MCP tool call; in non-interactive `codex exec` (approval policy `never`) the call is refused, so test Codex in an interactive session.

## Evaluation

`eval/questions.yaml` is a fixed set of 25 questions. `eval/run.py` asks `/api/search` each one (top 5, `max_tier=local_only`) and counts a hit when every `expect` word appears in the results. One row is appended to `eval/results.csv` per run (date, label, hits, total). Scores only, no memory text.

```bash
uv run python eval/seed.py        # once: adds 19 project facts so the questions have answers
uv run python eval/run.py day7    # prints PASS/FAIL per question and the hit rate
```

Rules: never edit a question to improve a score, and fix a FAIL by adding the missing memory (`ctx add`), not by changing the question. First score (Day 7): **22/25 = 88%**. The three misses (q02, q13, q24) were search misses, not missing memories. This first score is optimistic, because the questions were written after the seed facts. Add your own personal questions for a fairer number.

## The `ctx` command

```bash
alias ctx='uv run --project ~/code/context-layer python -m ctxd.cli'   # add to ~/.bashrc

ctx add "Nishkarsh prefers short answers" --kind preference   # defaults: --scope me --tier private
ctx search "what am I studying"                               # defaults: --max-tier local_only --k 5
ctx context --q "how is it stored" --scope project:context-layer
ctx park "idea for later"                                     # saved as an idea, local_only
```

`CTX_API` sets the server address (default `http://localhost:8765`) and `CTX_TOKEN` an optional Bearer token. Errors print one line and exit with code 1.

## Project layout

```
ctxd/        the service: main.py, db.py, memories.py, search.py, context.py, mcp_server.py, proxy.py, cli.py, embed.py, vectors.py
eval/        fixed question set, run.py (hit rate), seed.py (project facts), results.csv (scores only)
tests/       pytest suite with synthetic data
docs/        plan and daily lessons
```

## Tests

```bash
uv run pytest
```

Tests (including the MCP tools, which are called directly) use a temporary database and mocked embedding and Qdrant calls, so they need neither Ollama nor Qdrant and never touch real data.

## Docs

- `docs/plan.md`: the 30-day plan, architecture and decisions (finished days are ticked)
- `docs/guide/`: one lesson per day
- `DECISIONS.md`: locked decisions, plus the ones added during the build
- `AGENTS.md`: working rules for AI agents helping on this project, and the code layout
- `LEARNING.md`: the author's daily log

This repo holds code only. Memory data lives outside it, in `~/ctx-data` and a separate private `context-vault` repo.
