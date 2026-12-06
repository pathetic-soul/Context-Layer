# Decisions (locked until 15 December)

These are settled. Copy them into `DECISIONS.md` on day 1 and do not reopen them before 15 December.

| Area | Decision |
| --- | --- |
| Purpose | Personal infrastructure, research testbed for "When Should an AI Forget?", and a public open-source project |
| Clients | Claude app and Claude Code, Codex, ChatGPT, Cursor, Gemini, Hermes, OpenClaw, raw Ollama models |
| Devices | Omen (host), your phone, Redmi 8 satellite |
| Host | Native Ubuntu on the Omen (RTX 4050 6 GB, 64 GB RAM) |
| Core | Your own thin core. No Mem0, Letta or Graphiti |
| Stack | Python and FastAPI for the core, TypeScript and Next.js for the dashboard |
| Stores | SQLite for the raw log, metadata and keyword search. Qdrant for vectors |
| Source of truth | Hybrid: markdown files for profile and project decisions, database for episodic logs and code knowledge |
| Starting data | Clean start. Nothing imported |
| Raw transcripts | Kept forever, append-only |
| What to remember | You and your preferences, project decisions, code knowledge, cross-tool chat history |
| First scopes | `me` (global) and `project:context-layer`. Other projects after v1 |
| Models | Small local model for sensitive extraction, 12 to 14B model on CPU for the nightly digest, cloud API for non-sensitive extraction |
| Privacy | Three tiers. Local-only: secrets, family and personal life, money and documents, unreleased research and SIH work |
| Conflicts | Both versions kept, newer one held for your review |
| Forgetting | Hooks and full logging in v1. Real policy later |
| Review | Daily digest |
| Backups | Private GitHub repo plus an offline copy |
| Evaluation | Personal question set and usage metrics in v1. LoCoMo after v1 |
| Budget | Under ₹500 a month |

Two repos keep "public project" and "local-only research" apart: `context-layer` holds code and becomes public, `context-vault` holds your data and stays private. No memory content is ever committed to the code repo.

## Added during build

| Day | Decision |
| --- | --- |
| 6 | MCP tools write and read at tier `private` only, so `local_only` never leaves through MCP. A real per-client tier arrives on Day 15 |
| 7 | Claude Code and Codex connect to `http://localhost:8765/mcp` with user-level config. Both read an instruction file telling them to call `context` first and `remember` decisions |
| 7 | The question set in `eval/questions.yaml` is fixed. A FAIL is fixed by adding the missing memory, never by editing the question |
| 7 | Logs go to journald only, never to files |
| 8 | The proxy is a passthrough to Ollama's own OpenAI-compatible `/v1`, not a translation layer. Streaming relays lines as they arrive and has no timeout; the router is included before the `/` MCP mount |
