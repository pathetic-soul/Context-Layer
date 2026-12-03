# Day 7: connect two agents, measure, demo

Week 1 · planned Sat 21 Nov

**Why today matters.** This is the first moment the project solves your actual problem: two different agents sharing what they know. You also start measuring, so every later change can be judged by a number instead of a feeling.

## Learn first

- **Each agent has its own config for MCP servers.** Claude Code uses a `claude mcp add` command. Codex reads `~/.codex/config.toml`. Both point at the same URL.
- **Instruction files.** `CLAUDE.md` (for Claude Code) and `AGENTS.md` (for Codex) are read at the start of every session. They are where you tell the agent "use the memory tools".
- **Retrieval hit rate** is your first metric: for each question in your set, does the right fact appear in the top 5 results? 20 hits out of 25 questions is 80%.
- **A fixed question set** works like a test exam you re-sit after every change. Write it once and don't edit the questions to make scores look better.

## Do it

1. Connect Claude Code (user scope means every project sees it):

```bash
claude mcp add --scope user --transport http ctx http://localhost:8765/mcp
claude mcp list        # expect ctx ... connected
```

2. Connect Codex. Open `~/.codex/config.toml` and add:

```toml
[mcp_servers.ctx]
url = "http://localhost:8765/mcp"
```

Start `codex` and type `/mcp`. `ctx` should be listed with three tools.

3. Tell both agents to use it. Put the same text in `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` (create them if missing):

```markdown
## Memory (ctx)
- At the start of every task, call the ctx `context` tool. Use scope
  `project:<repo folder name>` inside a repo, otherwise `me`.
- When we make a decision that should outlive this session (architecture,
  naming, a tool choice, a preference I state), call `remember` with one
  short third-person sentence. Tell me what you saved.
- Never save secrets, keys or passwords.
```

4. Run the demo. In `~/code/context-layer`, open Claude Code and say: "Let's decide that ctxd logs go to journald only, never to files. Remember that." Check it called `remember`. Close it. Open Codex in the same folder and ask: "Where should ctxd write its logs?"

5. Write the question set. `uv add pyyaml`, then create `eval/questions.yaml` with 25 questions whose answers are in your memories. `expect` lists words that must appear in the top results:

```yaml
- id: q01
  question: What laptop do I use?
  scopes: [me]
  expect: ["omen"]
- id: q02
  question: Which vector database does the memory layer use?
  scopes: [me, project:context-layer]
  expect: ["qdrant"]
- id: q03
  question: How do I like answers to be written?
  scopes: [me]
  expect: ["short"]
```

Write at least 5 questions phrased with *different* words from the memory, to test the vector side.

6. Create `eval/run.py`:

```python
import csv
import datetime
import sys
from pathlib import Path

import httpx
import yaml

API = "http://localhost:8765"
questions = yaml.safe_load(Path("eval/questions.yaml").read_text())
label = sys.argv[1] if len(sys.argv) > 1 else "run"

hits = 0
for q in questions:
    r = httpx.get(f"{API}/api/search", params={
        "q": q["question"], "scopes": ",".join(q["scopes"]), "max_tier": "local_only", "k": 5})
    text = " ".join(m["text"] for m in r.json()).lower()
    ok = all(word.lower() in text for word in q["expect"])
    hits += ok
    print(("PASS" if ok else "FAIL"), q["id"], q["question"])

score = hits / len(questions)
print(f"\nretrieval hit rate: {hits}/{len(questions)} = {score:.0%}")
with open("eval/results.csv", "a", newline="") as f:
    csv.writer(f).writerow([datetime.date.today(), label, hits, len(questions)])
```

Run it: `uv run python eval/run.py day7`

## Check it worked

- Codex answers "journald" without being told, and you can see it called `context` or `search`.
- `eval/results.csv` has its first row. Write the score in `LEARNING.md`.
- For each FAIL, you know whether the memory is missing or search missed it. Fix missing memories with `ctx add`, but don't change the questions.

## If it breaks

- **The agent never calls the tool.** Ask it directly: "call ctx context". If that works, strengthen the instruction file. If not, check `claude mcp list` or `/mcp` in Codex.
- **Codex can't connect.** Check the TOML syntax: the section name must be `[mcp_servers.ctx]`, with an underscore.

## Commit, demo and log

Commit with "day 7: agents connected, eval set, first score". Record a 30-second screen capture of the demo. Post it on X if you want the outside pressure. Saturday is also your buffer: finish anything from days 1 to 6 first. Log question: which FAIL surprised you, and why did it fail?
