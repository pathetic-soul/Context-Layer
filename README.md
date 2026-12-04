# context-layer

`ctxd` is a memory and context layer shared by local models (Ollama, Hermes, OpenClaw) and cloud agents (Claude, Codex, ChatGPT, Cursor, Gemini).

Status: work in progress, built over 30 days. Done so far: Day 1 (FastAPI skeleton), Day 2 (SQLite raw event log), Day 3 (embeddings, Qdrant, keyword index, saving memories).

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

The SQLite database lives at `~/ctx-data/ctx.db` (override the folder with `CTX_DATA`).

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
