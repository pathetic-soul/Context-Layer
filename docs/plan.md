# Context Layer: 30-Day Build Plan

Written 14 November 2026 for Nishkarsh Jain.

## Summary

By 14 December you run one service on the Omen, `ctxd`, that every agent you use reads from and writes to. Local models get memory injected on every turn through a proxy. Claude Code and Codex get it through MCP and hooks. The Claude app, ChatGPT, your phone and the Redmi 8 reach it over Tailscale.

The budget is about 50 hours: 30 days at 10 to 15 hours a week. The plan is a daily task list, with a working demo at the end of each week.

Your answers were followed except in four places, where they could not work as given:

1. **Tailscale alone cannot serve cloud apps.** The Claude app and ChatGPT connect from their own servers, which are not on your tailnet. Tailscale covers your own devices. One public HTTPS endpoint (Tailscale Funnel) serves only public-tier memory to cloud apps.
2. **"Auto-inject every turn" is only possible where you control the prompt.** That is the proxy (local models, Hermes, OpenClaw) and Claude Code hooks. Chat apps cannot be injected into. They get an instruction to call the `context` tool first.
3. **"Immediate always" is split in two.** Capture of the raw log is instant. Extraction runs as soon as a session goes idle, through a router: sensitive text to a small local model, the rest to a free cloud API. With 6 GB of VRAM, local extraction waits if your chat model is loaded.
4. **Everything you selected is about 90 hours of work, not 50.** v1 keeps all four interfaces, tiers, the daily digest, the personal question set and usage metrics. The LoCoMo benchmark, the full dashboard, the knowledge graph and the RL policy move to days 31 to 60.

The main risk is the one you named: not finishing. The "Rules for finishing" section is aimed at that.

Step-by-step lessons for every day are in `guide/`.

## Decisions locked from your answers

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

## Architecture

One process, `ctxd`, owns all reads and writes. Every client goes through it, so tier checks, logging and conflict detection happen in one place.

```mermaid
flowchart TB
  L["Local models<br/>Ollama, Hermes, OpenClaw"] -- "proxy /v1 · local_only" --> C
  K["Coding agents<br/>Claude Code, Codex, Cursor"] -- "MCP + hooks · private" --> C
  D["Your devices<br/>phone, Redmi 8"] -- "REST over Tailscale · tier per device" --> C
  A["Cloud apps<br/>Claude app, ChatGPT"] -- "MCP via Funnel · public only" --> C
  C["ctxd on the Omen, port 8765<br/>tier check, hybrid retrieval, conflict check, retrieval log"]
  C --> S["SQLite<br/>raw log, metadata, keyword index"]
  C --> Q["Qdrant<br/>vector index, tier and scope filters"]
  C --> V["Markdown vault<br/>profile, decisions, digests, in git"]
  C --> E["Extractors<br/>local model, or cloud API if safe"]
```

The label on each arrow gives the transport and the highest tier that client group can read.

| Component | What it is | Runs on |
| --- | --- | --- |
| `ctxd` | FastAPI app on port 8765. Serves REST at `/api`, MCP at `/mcp`, the OpenAI-compatible proxy at `/v1` | Omen, systemd user service |
| SQLite | One file in WAL mode: `events` (raw log), `memories`, `conflicts`, `retrievals`, `clients`, plus an FTS5 keyword index | Omen |
| Qdrant | Vector index, one collection, payload filters on tier and scope | Omen, Docker container or the standalone binary |
| Ollama | `nomic-embed-text` for embeddings, one 3 to 4B model for extraction, one 12 to 14B model on CPU for the digest | Omen |
| Cloud extractor | Free-tier API (Groq, which you already use for speech-to-text) for non-sensitive text | Cloud |
| `context-vault` | Git repo of markdown: `me/`, `projects/context-layer/`, `digests/` | Omen, pushed to private GitHub |
| Dashboard | Next.js app on port 3000: Digest, Review queue, Search | Omen, reachable on the tailnet |
| `ctx` | CLI over the REST API | Any device on the tailnet |

**Write path.** A turn is appended to `events` at once. When the session has been idle for two minutes, the router classifies the text locally, sends it to the local or cloud extractor, and gets candidate memories back. Each candidate is checked against its five nearest neighbours in the same scope: duplicate, update, contradiction or new. Contradictions go to the review queue. The rest are embedded and indexed.

**Read path.** A query runs against Qdrant and FTS5 in parallel. Results are fused by reciprocal rank, filtered by the client's maximum tier and the active scope, and trimmed to a token budget (600 tokens for auto-injection). Every retrieval is logged with its candidates, tokens and latency.

**VRAM.** The embedding model and a 3 to 4B extractor at Q4 fit beside each other in 6 GB. They do not fit beside a large chat model, so local extraction queues until the chat model unloads. The 12 to 14B digest model runs on CPU and RAM, at night.

## Memory model

A memory is one short statement with enough metadata to filter it, trace it and replay decisions about it later.

| Field | Values | Why it exists |
| --- | --- | --- |
| `kind` | `preference`, `profile`, `decision`, `code`, `episode`, `idea` | The four types you ranked, plus an idea parking lot |
| `scope` | `me`, `project:context-layer` | Keeps project memory out of unrelated chats |
| `tier` | `public`, `private`, `local_only` | Decides which clients may read it |
| `status` | `active`, `pending_review`, `superseded`, `archived` | Conflicts and history without deleting anything |
| `source_agent`, `source_session`, `source_event_ids` | Client name, session id, event rows | Provenance, needed for the research |
| `confidence` | 0 to 1, from the extractor | Low-confidence items surface in the digest |
| `created_at`, `last_accessed`, `access_count` | Timestamps and a counter | Inputs for any future retention policy |
| `superseded_by` | Memory id | Keeps the old version linked to the new |

### Tiers

| Tier | Who can read it | Examples |
| --- | --- | --- |
| `public` | Every client, including cloud apps on the public endpoint | Your stack, coding style, public project decisions |
| `private` | Clients on the Omen or the tailnet: Claude Code, Codex CLI, Cursor, phone. Their models still run in the cloud | College and schedule context, unpublished but non-sensitive project notes |
| `local_only` | Local models through the proxy, and the dashboard | Family and personal life, money and documents, unreleased research and SIH ideas |

Three rules keep this safe:

- **Fail closed.** A memory the classifier cannot place is `local_only`. New memories are never `public` by default. You promote them in the digest.
- **Secrets are never stored.** A scanner rejects API keys and tokens at write time and stores a pointer instead ("Groq key is in `~/.config/ctx/secrets`").
- **Classification happens locally, before routing.** Text is checked on the Omen first. Only text that passes goes to the cloud extractor.

### Conflicts

When a new memory contradicts an active one, both are kept. The old one stays active, the new one is `pending_review`, and the pair appears in the daily digest. You pick one, keep both, or edit. Duplicates only raise `access_count`.

### Forgetting hooks

v1 ships a `RetentionPolicy` interface with one method, `decide(memory, stats)`, returning retain, compress or discard. The default policy is `KeepAll`. "Discard" removes a memory from the index only. The raw event log is never touched.

Because every retrieval is logged with its candidates, you can replay any policy offline against real usage. That gives you your three research arms (full retention, static top-k, learned policy) on your own data before you train anything.

## Client wiring

Each client gets its own API key with a maximum tier, so a leaked or misbehaving client cannot read above its level.

| Client | How it reads | How it writes | Max tier |
| --- | --- | --- | --- |
| Ollama models, Hermes, OpenClaw | Base URL set to `http://localhost:8765/v1`. The proxy injects memory on every turn | The proxy logs every turn. Extraction runs when the session goes idle | `local_only` |
| Claude Code | MCP on localhost. A `SessionStart` hook loads the core profile, a `UserPromptSubmit` hook injects the top hits | A session-end hook posts the transcript to `/api/events`. The `remember` tool for explicit saves | `private` |
| Codex CLI and IDE | MCP entry in `~/.codex/config.toml` with `url` and `bearer_token_env_var`. `AGENTS.md` tells it to call `context` first | The `remember` tool, prompted by `AGENTS.md` whenever a decision is made | `private` |
| Cursor | MCP on localhost plus a rules file with the same instruction | The `remember` tool | `private` |
| Claude app (web, phone) | Custom connector to the public endpoint. A line in your profile instructions tells it to call `context` | The `remember` tool. Writes land as `pending_review` | `public` |
| ChatGPT | Custom MCP app in developer mode, if your plan allows it. Otherwise `ctx export` pasted into custom instructions | Same as the Claude app where tools are allowed. Otherwise none | `public` |
| Gemini | `ctx export --tier public` pasted into its saved instructions. No MCP route is assumed | None in v1 | `public` |
| Your phone | Dashboard over Tailscale, added to the home screen | Share-sheet shortcut that posts to `/api/capture` | `private` |
| Redmi 8 satellite | REST over Tailscale: `GET /api/context` | `POST /api/events` | `local_only` |

The MCP server exposes three tools only: `context` (core profile plus top hits for a query), `search`, and `remember`. A small surface is easier for every agent to use correctly.

Two limits to plan around:

- **The Omen must be awake.** When the laptop sleeps, the phone, the satellite and cloud apps lose memory. Under ₹500 a month this is the right trade for v1. A small always-on host is a day-31 option.
- **Chat apps only recall when they choose to call the tool.** The instruction helps but is not a guarantee. Expect the proxy and Claude Code to feel automatic, and the chat apps to feel like a tool you sometimes have to ask for.

## 30-day task list

Weekdays are about 1.5 hours, weekend days about 3 hours, roughly 13 hours a week. Each week ends on a Saturday demo. Saturdays also carry the buffer for anything that slipped. If you start on Monday 16 November instead of Sunday 15, move every date by one day.

### Week 1 (15 to 21 Nov): a core that remembers

Demo: you tell Claude Code a decision, open Codex, and Codex knows it.

- [ ] **Day 1, Sun 15 Nov.** Create both repos. Set up the `uv` project and a FastAPI skeleton with `/health` on port 8765. Write `DECISIONS.md` from this doc. Add a systemd user service so `ctxd` starts on login.
- [ ] **Day 2, Mon 16 Nov.** SQLite schema in WAL mode: `events`, `memories`, `conflicts`, `retrievals`, `clients`. Migrations. `POST /api/events` appends to the raw log.
- [ ] **Day 3, Tue 17 Nov.** Start Qdrant. Pull `nomic-embed-text`. `POST /api/memories` embeds and upserts. Add the FTS5 table.
- [ ] **Day 4, Wed 18 Nov.** Hybrid search: Qdrant plus FTS5, fused by reciprocal rank, with tier and scope filters. `GET /api/search`.
- [ ] **Day 5, Thu 19 Nov.** The `ctx` CLI: `add`, `search`, `context`, `park`. Add 15 real memories about yourself and this project by hand.
- [ ] **Day 6, Fri 20 Nov.** Mount the MCP server at `/mcp` with `context`, `search` and `remember`. Test each tool with the MCP inspector.
- [ ] **Day 7, Sat 21 Nov.** Connect Claude Code and Codex CLI. Add the instruction to `CLAUDE.md` and `AGENTS.md`. Run the demo. Write the 25-question personal set in `eval/questions.yaml` and record the first score.

### Week 2 (22 to 28 Nov): automatic capture and injection

Demo: a local model answers questions about you and this project with nothing pasted in.

- [ ] **Day 8, Sun 22 Nov.** OpenAI-compatible proxy at `/v1/chat/completions`, streaming through to Ollama. Reuse the proxy code from `ollama-rag-server`.
- [ ] **Day 9, Mon 23 Nov.** Injection: retrieve for the last user message, add a system block of at most 600 tokens, log the retrieval.
- [ ] **Day 10, Tue 24 Nov.** Capture: the proxy writes every turn to `events`. Point Hermes and OpenClaw at the proxy.
- [ ] **Day 11, Wed 25 Nov.** Extraction prompt with a JSON schema (kind, scope, text, confidence). Try three small models on ten real sessions and pick one.
- [ ] **Day 12, Thu 26 Nov.** Model router: local classification first, then local or cloud extractor, with a local fallback when offline. Trigger on two minutes of session idle.
- [ ] **Day 13, Fri 27 Nov.** Claude Code hooks: load the core profile at session start, inject top hits on each prompt, post the transcript at session end.
- [ ] **Day 14, Sat 28 Nov.** Duplicate and conflict check on write. Contradictions go to `pending_review`. Re-run the question set. Buffer.

### Week 3 (29 Nov to 5 Dec): tiers, review and safety

Demo: the daily digest arrives at 21:30 and you resolve a conflict in the browser.

- [ ] **Day 15, Sun 29 Nov.** Per-client API keys with a maximum tier. Secret scanner. Local classifier for the four local-only categories, failing closed. Write 20 test cases and make all of them pass.
- [ ] **Day 16, Mon 30 Nov.** Vault sync: render profile and project decisions to markdown in `context-vault`. `ctx vault-sync` re-imports files you edit by hand.
- [ ] **Day 17, Tue 1 Dec.** Next.js dashboard skeleton with a Search page over the REST API.
- [ ] **Day 18, Wed 2 Dec.** Review queue page: approve, reject, pick a winner, change tier.
- [ ] **Day 19, Thu 3 Dec.** Daily digest on a systemd timer: new memories, conflicts, low-confidence items, tier promotions to approve. Saved to `digests/` and shown on a Digest page.
- [ ] **Day 20, Fri 4 Dec.** `RetentionPolicy` interface with `KeepAll`. Complete the retrieval log (tokens, latency, hits). `ctx stats`.
- [ ] **Day 21, Sat 5 Dec.** Backups: nightly push of the vault to private GitHub with local-only files encrypted with `age`, weekly copy to an external disk. Do one full restore. Buffer.

### Week 4 (6 to 12 Dec): every device and cloud app

Demo: you add a memory from your phone and the Claude app recalls it.

- [ ] **Day 22, Sun 6 Dec.** Tailscale on the Omen, your phone and the Redmi 8. Dashboard and REST reachable on the tailnet. Add the dashboard to your phone's home screen.
- [ ] **Day 23, Mon 7 Dec.** Phone share-sheet shortcut to `/api/capture`. A small client script on the Redmi 8 for `context` and `events`.
- [ ] **Day 24, Tue 8 Dec.** Tailscale Funnel exposing only the public-tier MCP route. Choose the auth method after checking what the Claude app's connectors accept.
- [ ] **Day 25, Wed 9 Dec.** Connect the Claude app. Add the `context` instruction to your profile. Test from the phone.
- [ ] **Day 26, Thu 10 Dec.** ChatGPT and Cursor. `ctx export --tier public` for apps with no MCP route.
- [ ] **Day 27, Fri 11 Dec.** Fix the five things that annoyed you most in three weeks of use. No new features.
- [ ] **Day 28, Sat 12 Dec.** Full question-set run through the proxy, Claude Code and Codex. Compare with days 7 and 14. Write the README with setup steps and the numbers.

### Release (13 to 14 Dec)

- [ ] **Day 29, Sun 13 Dec.** Install from the README on a clean user account. Fix what breaks. Tag `v0.1.0` and make the code repo public.
- [ ] **Day 30, Mon 14 Dec.** Write the X and LinkedIn launch posts with a 60-second demo and the before-and-after scores. Turn the next section into `ROADMAP.md`.

**Done means:** each of the three paths (a local model through the proxy, Claude Code, Codex) answers at least 20 of your 25 questions correctly, and no `local_only` memory appears in any cloud client's retrieval log. The 20-of-25 bar is a proposed target. Change it once you see the day-7 score.

## Days 31 to 60

Everything cut from v1 has a slot. Nothing below starts before `v0.1.0` is tagged.

| When | Work | Why it waited |
| --- | --- | --- |
| Week 5 | More scopes: VERA and Hermes, the forgetting research, SIH 2026, growth work | One scope proves the design. More scopes before that multiply bugs |
| Weeks 5 to 6 | LoCoMo harness running against `ctxd` | Needs a stable read and write path first |
| Weeks 6 to 7 | Heuristic retention policy (decay plus compression), compared with `KeepAll` and static top-k by replaying your logs | Needs four weeks of real retrieval logs |
| Weeks 7 to 8 | Full dashboard: memory browser, timeline, per-client activity | The three v1 pages cover daily use |
| Week 8 onward | RL-trained retain, compress, discard policy | The research contribution. Depends on the two rows above |
| Only if needed | Knowledge graph of entities and relations | Add it if the question set shows multi-hop failures. Skip it otherwise |
| Only if needed | Always-on host with a synced copy of public-tier memory | Add it if the sleeping laptop becomes a daily irritation |

Your end-term exams probably fall in this window. If they land inside the first 30 days instead, pause at the nearest Saturday demo and resume from there. Each week is built to stand on its own.

## Rules for finishing

You said earlier attempts stalled because a newer idea arrived or college and events took the time. These five rules are aimed at those two causes.

1. **Park every new idea in the system itself.** From day 5, `ctx park "idea"` stores it as `kind: idea`. Parked ideas appear in the digest. None may be started before 15 December.
2. **The scope is frozen.** The feature list is this doc. A feature not listed here goes into `ROADMAP.md`, even a good one.
3. **Every day has a 25-minute version.** On an exam or event day, do the smallest piece of that day's task and stop. Two missed days are absorbed by the Saturday buffer. A third means cutting a task, not extending the plan.
4. **Never skip a Saturday demo.** If the week's work is incomplete, demo what works. A demo each week is what keeps the project usable at any stopping point.
5. **Use it for its own development from day 7.** All Claude Code and Codex work on this project runs with the memory connected. If it is annoying to use, you find out in week 1.

If you want outside pressure, post each Saturday demo on X. It fits your build-in-public goal and costs ten minutes.

## Check before you build

The product details below come from search results read on 14 November 2026, not from full reads of each page. These tools change often, so confirm each one on the day you wire it up.

| Day | What to confirm | Where |
| --- | --- | --- |
| 7 | Codex keeps MCP servers in `~/.codex/config.toml`. A remote server takes a `url` and an optional `bearer_token_env_var` | [Codex MCP docs](https://developers.openai.com/codex/mcp) |
| 13 | Claude Code `SessionStart` and `UserPromptSubmit` hooks can add text to the model's context | [Claude Code hooks guide](https://claude.com/blog/how-to-configure-hooks) |
| 24 | Which auth the Claude app's custom connectors accept for a remote MCP server. This decides how the public endpoint is protected | Anthropic's connector documentation |
| 26 | Whether your ChatGPT plan allows custom MCP apps with write tools. Sources disagree on what individual plans get | [OpenAI help: developer mode and MCP apps](https://help.openai.com/en/articles/12584461-connectors-in-chatgpt) |
| 26 | Whether the Gemini app can connect to a custom MCP server. The plan assumes it cannot | Google's Gemini documentation |

Not looked up, and worth five minutes each on the day: the current Groq free-tier limits (day 12), and which 3 to 4B and 12 to 14B models are best on Ollama this month (day 11).
