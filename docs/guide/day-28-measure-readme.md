# Day 28: measure everything, write the README

Week 4 · planned Sat 12 Dec

**Why today matters.** "It works" isn't convincing. "Retrieval hit rate went from 64% to 88%, and 0 private memories reached a cloud client in 4 weeks" is. Today you produce the numbers for the README, your posts, and your research proposal.

## Learn first

- **Retrieval vs answer quality.** Your eval so far checks whether the right fact was *found*. Today you also check whether the final *answer* was right, end to end, through each path.
- **The bar from the plan:** each path answers at least 20 of 25 questions, and the leak count is 0. Use the number you set after day 7 if you changed it.
- **A README is the front door of a public project.** Someone should understand what it is in 10 seconds, and have it running in 30 minutes.

## Do it

1. **Proxy path, automated.** Create `eval/answers.py`. For each question, send it to a local model through the proxy (with the right `X-Ctx-Scope` header and the hermes key), then check the `expect` words appear in the answer. Reuse the loop from `eval/run.py`, swapping the search call for a chat call with the OpenAI library from day 8. Run it: `uv run python eval/answers.py`.
2. **Claude Code and Codex, by hand.** Fresh session each, ask all 25 questions (or the first 10 if you're short on time, and say so in the README). Mark right or wrong in a table in `eval/manual-day28.md`.
3. **Leak check.** Run day 24's SQL, and the same query for `private` clients reading `local_only`:

```sql
SELECT r.client, COUNT(*) AS leaks
FROM retrievals r, json_each(r.returned) j
JOIN memories m ON m.id = j.value
JOIN clients c ON c.name = r.client
WHERE (c.max_tier = 'private' AND m.tier = 'local_only')
   OR (c.max_tier = 'public' AND m.tier != 'public')
GROUP BY r.client;
```

No rows means no leaks. (`cloud-public` isn't in `clients`, so day 24's query covers it.)

4. **Usage.** Paste `ctx stats` output.
5. **Write `README.md`.** Suggested sections:
    - One sentence on what it is, and a GIF or screenshot.
    - Why: the four pain points (re-explaining yourself, lost decisions, local models knowing nothing, no shared state).
    - How it works: the architecture diagram from `docs/plan.md`, and one paragraph.
    - Results: the score history from `eval/results.csv`, the three paths' scores, and the leak count.
    - Quick start: every command from Day 0 to day 7, condensed.
    - Connecting clients: links to `docs/clients/`.
    - Privacy model: the three tiers and what they mean.
    - Status and roadmap, with a link to `ROADMAP.md`.

## Check it worked

A results table with three paths, each with a score out of 25, and a leak count of 0. A README a classmate could follow.

## Commit, demo and log

Commit with "day 28: end-to-end eval, leak checks, README". This Saturday's demo is the before-and-after numbers. Log question: which path scored lowest, and is it retrieval or the model's fault?
