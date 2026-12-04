# context-layer

`ctxd` is a memory and context layer shared by local models (Ollama, Hermes, OpenClaw) and cloud agents (Claude, Codex, ChatGPT, Cursor, Gemini).

Status: work in progress, built over 30 days. Done so far: Day 1 (FastAPI skeleton), Day 2 (SQLite raw event log), Day 3 (embeddings, Qdrant, keyword index, saving memories), Day 4 (hybrid search with tier and scope filters, retrieval log), Day 5 (context block, `/api/context`, `ctx` CLI).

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

## API so far

| Endpoint | What it does |
| --- | --- |
| `GET /health` | Liveness check |
| `POST /api/events` | Appends a raw turn to the append-only `events` log |
| `POST /api/memories` | Saves a memory: SQLite row, FTS5 keyword index and Qdrant vector. `kind` and `tier` are validated (422 on bad values). `tier` defaults to `local_only` |
| `GET /api/search` | Hybrid search. Params: `q` (required), `scopes` (comma list, default `me`), `max_tier` (default `private`), `k` (1 to 50, default 8). Returns memories with a fused `score`. 422 on an unknown tier or empty scopes |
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

## The `ctx` command

```bash
alias ctx='uv run --project ~/code/context-layer python -m ctxd.cli'   # add to ~/.bashrc

ctx add "Nishkarsh prefers short answers" --kind preference   # defaults: --scope me --tier private
ctx search "what am I studying"                               # defaults: --max-tier local_only --k 5
ctx context --q "how is it stored" --scope project:context-layer
ctx park "idea for later"                                     # saved as an idea, local_only
```

`CTX_API` sets the server address (default `http://localhost:8765`) and `CTX_TOKEN` an optional Bearer token. Errors print one line and exit with code 1.

## Tests

```bash
uv run pytest
```

Tests use a temporary database and mocked embedding and Qdrant calls, so they need neither Ollama nor Qdrant and never touch real data.

## Docs

- `docs/plan.md`: the 30-day plan, architecture and decisions
- `docs/guide/`: one lesson per day
- `AGENTS.md`: working rules for AI agents helping on this project

This repo holds code only. Memory data lives outside it, in `~/ctx-data` and a separate private `context-vault` repo.
