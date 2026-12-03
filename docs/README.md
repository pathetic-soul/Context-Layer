# context-layer docs

A memory and context layer shared by local models (Ollama, Hermes, OpenClaw) and cloud agents (Claude, Codex, ChatGPT, Cursor, Gemini). Built in 30 days, from zero, by Nishkarsh.

## Files

| File | What it is | Who reads it |
| --- | --- | --- |
| `AGENTS.md` | Project brief and working rules for any AI agent helping on this project | Agents (Claude Code, Codex, Cursor) |
| `plan.md` | The 30-day plan: decisions, architecture, memory model, client wiring, task list, rules for finishing | You and agents |
| `guide/00-how-to-use.md` | Daily routine, learning log, how to get unstuck | You |
| `guide/00a-concepts.md` | Every idea in the project, in plain words | You |
| `guide/00b-setup.md` | Day 0: install and check your toolkit on Ubuntu | You |
| `guide/day-01-*.md` to `guide/day-30-*.md` | One lesson per day: why, learn first, steps with code, checks, common errors, commit and log | You, and the agent helping you that day |

## How to use these with agents

1. Copy this folder into the code repo as `docs/`, and copy `AGENTS.md` to the repo root. Codex reads `AGENTS.md` automatically. For Claude Code, create a `CLAUDE.md` at the repo root containing one line: `@AGENTS.md`.
2. At the start of each day's session, tell the agent which lesson you're on: "We're on day 4. Read `docs/guide/day-04-hybrid-search.md` and help me work through it."
3. Feed only the current day's file plus `AGENTS.md`. The whole guide at once wastes context and tempts the agent to build ahead.
4. When a day changes a decision, update `plan.md` (the "Decisions locked" table) so every agent sees the change.

## Day index

| Week | Days |
| --- | --- |
| Week 1: a core that remembers | 01 first server · 02 database · 03 embeddings · 04 hybrid search · 05 context and CLI · 06 MCP server · 07 connect agents and measure |
| Week 2: automatic capture and injection | 08 proxy · 09 injection · 10 capture · 11 extraction · 12 router and worker · 13 Claude Code hooks · 14 duplicates and conflicts |
| Week 3: tiers, review and safety | 15 keys and tiers · 16 vault · 17 dashboard · 18 review queue · 19 digest · 20 forgetting hook · 21 backups |
| Week 4 and release | 22 Tailscale · 23 phone and satellite · 24 public endpoint · 25 Claude app · 26 ChatGPT, Cursor, export · 27 fix annoyances · 28 measure and README · 29 go public · 30 launch |

None of the code in the guide has been run. Where a library or product changes often, the lesson says what to check against its docs.
