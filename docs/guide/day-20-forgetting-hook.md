# Day 20: the forgetting hook and usage stats

Week 3 · planned Fri 4 Dec

**Why today matters.** This is where the project becomes your research testbed. You don't build a forgetting policy yet. You build the socket it plugs into, and make sure every number the research needs is being recorded from now on.

## Learn first

- **An interface** is a promise about shape: "any policy has a `decide(memory, stats)` method that returns retain, compress or discard". Code that runs policies doesn't care which policy it gets. In Python this is written as a `Protocol`.
- **`KeepAll`** is the simplest policy: always retain. It's your baseline, the "full retention" arm of your proposal.
- **Discard means hide, not delete.** A discarded memory is archived and removed from search. Its row and the raw log stay, so any decision can be undone and studied.
- **Logging decisions.** Every decision is written to a `policy_decisions` table with the policy's name. Later you can run two policies over the same history and compare what each would have kept.
- **Offline replay.** Because `retrievals` records which memories were candidates and which were returned for every query, you can ask afterwards: "If policy X had discarded these memories in week 2, how many of these queries would have lost their answer?" No new experiments needed, just your logs.

## Do it

1. Add migration 4 in `db.py`:

```python
    """
    CREATE TABLE policy_decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        policy TEXT NOT NULL,
        memory_id TEXT NOT NULL,
        decision TEXT NOT NULL,
        applied INTEGER NOT NULL DEFAULT 0
    );
    """,
```

2. Create `ctxd/policy.py`:

```python
import datetime
from typing import Literal, Protocol

from . import memories

Decision = Literal["retain", "compress", "discard"]


class RetentionPolicy(Protocol):
    name: str

    def decide(self, memory: dict, stats: dict) -> Decision: ...


class KeepAll:
    name = "keep_all"

    def decide(self, memory: dict, stats: dict) -> Decision:
        return "retain"


def stats_for(conn, memory: dict) -> dict:
    created = datetime.datetime.fromisoformat(memory["created_at"].replace("Z", "+00:00"))
    age_days = (datetime.datetime.now(datetime.timezone.utc) - created).days
    returned = conn.execute("SELECT COUNT(*) FROM retrievals WHERE returned LIKE ?",
                            (f'%"{memory["id"]}"%',)).fetchone()[0]
    return {"age_days": age_days, "access_count": memory["access_count"],
            "times_returned": returned, "confidence": memory["confidence"]}


def run(conn, policy: RetentionPolicy, apply: bool = False) -> dict:
    counts = {"retain": 0, "compress": 0, "discard": 0}
    rows = conn.execute("SELECT * FROM memories WHERE status = 'active'").fetchall()
    for row in rows:
        m = dict(row)
        decision = policy.decide(m, stats_for(conn, m))
        counts[decision] += 1
        with conn:
            conn.execute("INSERT INTO policy_decisions (policy, memory_id, decision, applied) VALUES (?, ?, ?, ?)",
                         (policy.name, m["id"], decision, int(apply)))
        if apply and decision == "discard":
            memories.set_status(conn, m["id"], "archived")
        # "compress" is recorded only, until a compression step exists
    return counts
```

`apply=False` is a dry run: decisions are logged but nothing changes. That's how you'll test real policies safely later.

3. Run `KeepAll` nightly. In `digest.main()`, before `build`, add `policy.run(conn, policy.KeepAll(), apply=True)` (and `from . import policy`).

4. Add a `ctx stats` command (direct database access) that prints what you'll put in the README and the research:

```python
@app.command()
def stats():
    """Counts, usage and latency."""
    from ctxd import db
    conn = db.connect()
    q = lambda sql: conn.execute(sql).fetchall()
    typer.echo("memories by status/tier:")
    for r in q("SELECT status, tier, COUNT(*) n FROM memories GROUP BY status, tier ORDER BY n DESC"):
        typer.echo(f"  {r['status']:15} {r['tier']:11} {r['n']}")
    typer.echo("memories by kind:")
    for r in q("SELECT kind, COUNT(*) n FROM memories WHERE status='active' GROUP BY kind"):
        typer.echo(f"  {r['kind']:11} {r['n']}")
    typer.echo("retrievals by client, last 7 days:")
    for r in q("""SELECT client, COUNT(*) n, AVG(latency_ms) ms, AVG(tokens) tok FROM retrievals
                 WHERE ts > strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days') GROUP BY client"""):
        typer.echo(f"  {r['client']:12} {r['n']:5} queries  {r['ms']:6.0f} ms  {r['tok']:5.0f} tokens")
    typer.echo(f"events stored: {q('SELECT COUNT(*) FROM events')[0][0]}")
```

5. Write a short `docs/research-data.md` in the repo describing each table the research will use (`events`, `memories`, `retrievals`, `policy_decisions`) and what each column means. Future you, writing the paper, will thank you.

## Check it worked

- `ctx stats` prints four sections with real numbers.
- After tonight's digest, `SELECT policy, decision, COUNT(*) FROM policy_decisions GROUP BY 1, 2;` shows `keep_all | retain | <number of active memories>`.

## If it breaks

- **`fromisoformat` error.** Older Python versions don't accept the `Z`. The `.replace("Z", "+00:00")` handles that. Make sure you're on 3.12: `uv run python --version`.
- **`stats` is slow.** The `LIKE` search over `retrievals` scans the whole table. Fine for now. If it grows past about 100,000 rows, add a `retrieval_hits(retrieval_id, memory_id)` table instead.

## Commit and log

Commit with "day 20: retention policy interface, KeepAll, stats". Log question: sketch, in words, a simple policy you'd test first against KeepAll.
