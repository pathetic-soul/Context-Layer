# Day 14: duplicates and conflicts

Week 2 · planned Sat 28 Nov

**Why today matters.** After a week of automatic extraction, you'll have "Nishkarsh uses Qdrant" saved five times, and maybe "uses ChromaDB" from an old chat. Today every new memory is compared with what's already there before it is saved.

## Learn first

- **Four outcomes for a new candidate.** *Duplicate*: same fact, already saved, so just count it. *Update*: same topic, newer value ("now uses Qdrant" vs "uses ChromaDB"). *Contradiction*: the two can't both be true. *New*: nothing similar exists.
- **Similarity narrows, a model decides.** Cosine similarity cheaply finds the 5 nearest saved memories. Only if the closest one is fairly similar do you ask an LLM to judge the pair, which is slower but understands meaning.
- **Thresholds are guesses until measured.** This guide starts at 0.92 ("almost certainly the same") and 0.80 ("worth asking the model"). Real scores depend on the embedding model. You'll print scores for pairs you know, and adjust.
- **You chose: conflicts go to review.** Updates and contradictions are saved with `status = pending_review` and a row in `conflicts`. The old memory stays active until you decide on day 18. Nothing is silently overwritten.

## Do it

1. Create `ctxd/dedupe.py`:

```python
import json
import os

import httpx

from . import memories, vectors
from .embed import embed
from .extract import OLLAMA
from .memories import TIERS

SAME = 0.92
CHECK = 0.80


def judge(old: str, new: str) -> str:
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=120, json={
        "model": os.environ["EXTRACT_MODEL"], "stream": False, "options": {"temperature": 0},
        "format": {"type": "object", "properties": {"relation": {"type": "string",
                   "enum": ["same", "update", "contradiction", "unrelated"]}}, "required": ["relation"]},
        "messages": [{"role": "user", "content":
            f"Statement A (older): {old}\nStatement B (newer): {new}\n"
            "Are they the same fact, is B an update of A, do they contradict, or are they unrelated?"}],
    })
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])["relation"]


def save_candidate(conn, text, kind, scope, tier, **source) -> tuple[str, str | None]:
    """Returns (outcome, memory_id)."""
    vec = embed([text])[0]
    near = vectors.query(vec, TIERS, [scope], limit=5)
    if near:
        best_id, best_score = near[0]
        if best_score >= SAME:
            relation = "same"
        elif best_score >= CHECK:
            old = conn.execute("SELECT text FROM memories WHERE id = ?", (best_id,)).fetchone()
            relation = judge(old["text"], text) if old else "unrelated"
        else:
            relation = "unrelated"

        if relation == "same":
            with conn:
                conn.execute("UPDATE memories SET access_count = access_count + 1 WHERE id = ?", (best_id,))
            return "duplicate", best_id
        if relation in ("update", "contradiction"):
            mid = memories.create_memory(conn, text, kind, scope, tier, status="pending_review",
                                         vector=vec, **source)
            with conn:
                conn.execute("INSERT INTO conflicts (existing_id, candidate_id, reason) VALUES (?, ?, ?)",
                             (best_id, mid, relation))
            return relation, mid

    mid = memories.create_memory(conn, text, kind, scope, tier, vector=vec, **source)
    return "new", mid
```

2. Use it in three places. In `worker.py`, replace the `memories.create_memory(...)` call with `dedupe.save_candidate(...)` (same arguments). In `mcp_server.py`'s `remember`, do the same, and return the outcome to the agent: `"duplicate: already known"` is useful feedback for it. In `main.py`'s `/api/memories`, do the same, so manual `ctx add` is checked too.

3. Calibrate the thresholds. Create `scratch/scores.py` that embeds pairs you know the answer to and prints their similarity:

```python
from ctxd.embed import embed

pairs = [
    ("Nishkarsh uses Qdrant for vectors", "The vector store is Qdrant"),                       # same
    ("context-layer uses ChromaDB", "context-layer uses Qdrant"),                              # update
    ("Nishkarsh prefers short answers", "Nishkarsh wants detailed explanations"),               # contradiction
    ("Nishkarsh uses an HP Omen", "The dashboard is built with Next.js"),                      # unrelated
]
for a, b in pairs:
    va, vb = embed([a, b])
    dot = sum(x * y for x, y in zip(va, vb))
    norm = (sum(x * x for x in va) * sum(y * y for y in vb)) ** 0.5
    print(f"{dot / norm:.3f}  {a}  |  {b}")
```

If "same" pairs score below 0.92, lower `SAME`. If unrelated pairs score above 0.80, raise `CHECK`. Write the final values and why in `DECISIONS.md`.

4. Test the flow through `ctx` and MCP: save a fact, save it again in other words, then save a contradicting one.

```sql
SELECT c.reason, a.text AS existing, b.text AS candidate
FROM conflicts c JOIN memories a ON a.id = c.existing_id JOIN memories b ON b.id = c.candidate_id;
```

5. Clean up the past week. Write `scratch/dedupe_existing.py` that loops over all active memories, oldest first, and checks each against the others with the same logic. Print what it *would* do first. Only then let it act.

6. Run the eval: `uv run python eval/run.py day14`.

## Check it worked

- Saving the same fact twice gives "duplicate" and no new row.
- The contradiction appears in the `conflicts` query, and the new memory is `pending_review`, so search doesn't return it yet.
- The eval score is the same as day 7 or better. Fewer duplicates often help, because duplicates crowd the top 5.

## If it breaks

- **Everything is a duplicate.** `SAME` is too low for your model. Use the calibration numbers.
- **Pending memories show up in search.** Their Qdrant payload says `active`. `create_memory` must pass `status` into the payload. Check day 3's code.

## Commit, demo and log

Commit with "day 14: duplicate and conflict detection". Saturday demo: ask a fresh local model three questions about you with nothing pasted in. Post the clip. Log question: what similarity did your "same" pairs actually get?
