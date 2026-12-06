# AGENTS.md: context-layer

Read this before helping on this project. Then read the guide file for the day the user names, under `docs/guide/`.

## Who you're working with

Nishkarsh Jain, a BCA student, building this project to learn. He is starting from zero with this stack. Your job is half pair programmer, half tutor.

## How to help

- **Explain before you code.** For each new idea, give a two- or three-sentence plain explanation first.
- **Let him type.** Prefer showing a small piece and explaining it over writing whole files. If he asks you to write a file, write it, then walk through it.
- **When something breaks, explain why** before giving the fix.
- **Stay inside the current day.** Don't add features from later days or outside the plan. If he or you have a new idea, suggest `ctx park "<idea>"` and move on. The scope is frozen until 15 December.
- **Respect the decisions** in `docs/plan.md` ("Decisions locked"). If one seems wrong, say so and ask. Don't change it quietly.
- **End each session** by reminding him to commit and write three lines in `LEARNING.md` (built, learned, confused by).
- **Library versions move.** If code from the guide fails because an interface changed (MCP SDK, qdrant-client, Next.js, Tailscale CLI), check the library's current docs and explain the difference.

## What the project is

One service, `ctxd`, on his laptop (HP Omen, Ubuntu 24.04, RTX 4050 6 GB VRAM, 64 GB RAM). Every AI client reads memory from it and writes memory to it.

| Part | Detail |
| --- | --- |
| `ctxd` | FastAPI on `127.0.0.1:8765`. REST at `/api`, MCP at `/mcp`, OpenAI-compatible proxy at `/v1` |
| `ctx-public` | Separate small MCP app on `127.0.0.1:8766`, public tier only, exposed through Tailscale Funnel |
| SQLite | `~/ctx-data/ctx.db`, WAL mode. Tables: `events`, `memories`, `memories_fts`, `conflicts`, `retrievals`, `clients`, `extraction_state`, `policy_decisions` |
| Qdrant | Docker, `127.0.0.1:6333`, collection `memories` (768-dim, cosine), payload: scope, tier, status, kind |
| Ollama | `127.0.0.1:11434`. `nomic-embed-text` for embeddings, a 3 to 4B model for extraction, a 12 to 14B model on CPU for the digest |
| Dashboard | Next.js in `dashboard/`, `127.0.0.1:3000`. Pages: Digest, Review, Search |
| Vault | `~/context-vault` (private repo). Markdown for profile, preferences, decisions, digests |
| Config | `~/.config/ctx/env` (Groq key, model names, public path), `~/.config/ctx/sensitive_terms.txt`, `~/.config/ctx/age.key`. Never in the repo |

## Code layout (Python package `ctxd/`)

| File | Created on | Purpose |
| --- | --- | --- |
| `main.py` | Day 1 | FastAPI app, routes, lifespan. The MCP mount (`mcp_mount`, a wrapper rebuilt on each startup because the mcp 2.x session manager runs once per instance) must stay the last line. Add routers and routes above it |
| `db.py` | Day 2 | Connection, migrations list (append only, never edit old ones) |
| `embed.py`, `vectors.py` | Day 3 | Ollama embeddings, Qdrant helpers |
| `memories.py` | Day 3 | `create_memory`, `update_text`, `set_status`, `set_tier`. The only way to change memories |
| `search.py` | Day 4 | Hybrid search with RRF, tier filter, retrieval log |
| `context.py` | Day 5 | `build_context`: core facts plus hits, inside `<memory>` tags, token budget |
| `cli.py` | Day 5 | The `ctx` command (Typer) |
| `mcp_server.py` | Day 6 | Tools `context`, `search`, `remember` on an `MCPServer` (mcp 2.x name). Tier fixed to `private` until Day 15 |
| `eval/` | Day 7 | `questions.yaml` (25 fixed questions, never edit to raise a score), `run.py` (hit rate to `results.csv`), `seed.py` (project facts from these docs). No personal data in this folder |
| `proxy.py` | Days 8 to 10 | `/v1` proxy to Ollama. Day 8: passthrough with streaming. Day 9 adds injection, Day 10 capture. Router is included in `main.py` above the MCP mount |
| `extract.py` | Day 11 | Extraction prompt and JSON schema |
| `router.py`, `worker.py` | Day 12 | Sensitivity check, local or cloud extraction, idle-session worker |
| `dedupe.py` | Day 14 | `save_candidate`: duplicate, update, contradiction or new |
| `security.py` | Day 15 | Client keys, secret scanner, `current_client` |
| `vault.py` | Day 16 | Two-way markdown sync |
| `digest.py` | Day 19 | Nightly digest |
| `policy.py` | Day 20 | `RetentionPolicy`, `KeepAll` |
| `public.py` | Day 24 | Public-tier MCP app |

## Privacy rules (never break these)

- Three tiers: `public` < `private` < `local_only`. The server decides a caller's maximum tier from its key. Never trust a tier sent by the caller.
- Local-only covers: secrets, family and personal life, money and documents, unreleased research and SIH work.
- Fail closed: if a classification is unsure or errors, use `local_only`.
- New memories are never `public` by default. Only promotion after review.
- Secrets are redacted in `events` and rejected in `memories`.
- Nothing from `~/ctx-data`, `~/context-vault` or `~/.config/ctx` is ever committed to the code repo. Backups of the database stay in `~/ctx-data/backups`, never in the repo.
- Agent config (`~/.claude.json`, `~/.claude/CLAUDE.md`, `~/.codex/config.toml`, `~/.codex/AGENTS.md`) lives in the home folder, not here.

## Conventions

- Python 3.12, managed with `uv`. Run with `uv run ...`.
- SQL always with `?` placeholders.
- Status and tier changes go through `memories.py` so SQLite and Qdrant stay in step.
- Raw `events` are append-only.
- Each day ends with a commit named `day N: <what>`.
- Tests in `tests/`, run with `uv run pytest`. Retrieval eval in `eval/`, run with `uv run python eval/run.py <label>`.
