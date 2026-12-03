# Day 16: the markdown vault

Week 3 · planned Mon 30 Nov

**Why today matters.** You chose a hybrid store: profile and project decisions should be plain files you can open, read and edit like notes. Today the database writes those files, and your edits to them flow back into the database.

## Learn first

- **One source of truth per kind of memory.** Profile, preferences, decisions and code conventions live in markdown, and the database follows them. Episodes and ideas stay database-only.
- **Two-way sync** means: read the files first (your edits win), apply them to the database, then rewrite the files from the database (so new memories from agents appear).
- **Hidden ids.** Each line ends with an HTML comment such as `<!-- id:3f1c... tier:private -->`. Markdown viewers hide it, but the sync uses it to know which memory a line is. A line without an id is new.
- **Tier by file.** `profile.md` holds `public` and `private` lines. `profile.local.md` holds `local_only` lines. Keeping them in separate files lets day 21 encrypt just the `.local.md` files before pushing to GitHub.
- **Deleting a line archives the memory.** Nothing is ever truly deleted. The raw log and the archived row remain, which the research needs.
- **Python `pathlib`** handles paths and files: `Path.read_text()`, `Path.write_text()`, `path.parent.mkdir()`.

## Do it

1. Add two helpers to `ctxd/memories.py`:

```python
def update_text(conn, mid: str, text: str) -> None:
    vec = embed([text])[0]
    row = conn.execute("SELECT scope, tier, status, kind FROM memories WHERE id = ?", (mid,)).fetchone()
    with conn:
        conn.execute("UPDATE memories SET text = ? WHERE id = ?", (text, mid))
        conn.execute("UPDATE memories_fts SET text = ? WHERE memory_id = ?", (text, mid))
    vectors.upsert(mid, vec, dict(row))


def set_status(conn, mid: str, status: str) -> None:
    with conn:
        conn.execute("UPDATE memories SET status = ? WHERE id = ?", (status, mid))
    vectors.set_payload(mid, {"status": status})
```

2. Create `ctxd/vault.py`:

```python
import re
import subprocess
from pathlib import Path

from . import memories

VAULT = Path.home() / "context-vault"
LINE = re.compile(r"^- (.+?)(?:\s*<!-- id:(\S+) tier:(\S+) kind:(\S+) -->)?\s*$")


def groups(conn):
    """Yield (folder, scope, kinds, default_kind) for every file group."""
    yield VAULT / "me" / "profile", "me", ("profile", "preference"), "profile"
    for (scope,) in conn.execute("SELECT DISTINCT scope FROM memories WHERE scope LIKE 'project:%'").fetchall():
        name = scope.split(":", 1)[1]
        yield VAULT / "projects" / name / "decisions", scope, ("decision", "code"), "decision"


def read_file(path: Path, tier_default: str, kind_default: str):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        m = LINE.match(line)
        if m:
            text, mid, tier, kind = m.groups()
            out.append({"text": text.strip(), "id": mid,
                        "tier": tier or tier_default, "kind": kind or kind_default})
    return out


def import_edits(conn) -> None:
    for base, scope, kinds, kind_default in groups(conn):
        lines = (read_file(base.with_suffix(".md"), "private", kind_default)
                 + read_file(base.with_suffix(".local.md"), "local_only", kind_default))
        if not lines:
            continue                       # no file yet: nothing to import
        in_file = set()
        for item in lines:
            if item["id"]:
                in_file.add(item["id"])
                row = conn.execute("SELECT text FROM memories WHERE id = ?", (item["id"],)).fetchone()
                if row and row["text"] != item["text"]:
                    memories.update_text(conn, item["id"], item["text"])
            else:
                mid = memories.create_memory(conn, item["text"], item["kind"], scope,
                                             item["tier"], source_agent="vault")
                in_file.add(mid)
        k = ",".join("?" * len(kinds))
        for row in conn.execute(f"SELECT id FROM memories WHERE scope = ? AND status = 'active' "
                                f"AND kind IN ({k})", (scope, *kinds)).fetchall():
            if row["id"] not in in_file:
                memories.set_status(conn, row["id"], "archived")


def render(conn) -> None:
    for base, scope, kinds, _ in groups(conn):
        k = ",".join("?" * len(kinds))
        rows = conn.execute(f"SELECT * FROM memories WHERE scope = ? AND status = 'active' "
                            f"AND kind IN ({k}) ORDER BY kind, created_at", (scope, *kinds)).fetchall()
        base.parent.mkdir(parents=True, exist_ok=True)
        for suffix, wanted in ((".md", ("public", "private")), (".local.md", ("local_only",))):
            body = [f"# {scope} ({', '.join(wanted)})", ""]
            body += [f"- {r['text']} <!-- id:{r['id']} tier:{r['tier']} kind:{r['kind']} -->"
                     for r in rows if r["tier"] in wanted]
            base.with_suffix(suffix).write_text("\n".join(body) + "\n")


def sync(conn) -> None:
    import_edits(conn)
    render(conn)
    subprocess.run(["git", "-C", str(VAULT), "add", "-A"], check=False)
    subprocess.run(["git", "-C", str(VAULT), "commit", "-qm", "ctx sync"], check=False)
```

`with_suffix(".md")` turns `.../me/profile` into `.../me/profile.md`. A line you add to `profile.md` can carry `tier:public` in its comment if you want it public. Lines without a comment get the file's default.

3. Add a CLI command (direct database access, like `client-add`):

```python
@app.command("vault-sync")
def vault_sync():
    """Import edits from ~/context-vault, then rewrite it from the database."""
    from ctxd import db, vault
    conn = db.connect()
    vault.sync(conn)
    typer.echo("vault synced")
```

4. Before day 21's encryption exists, keep private files off GitHub. In `~/context-vault/.gitignore`:

```
*.local.md
```

5. Run `ctx vault-sync`, then open `~/context-vault` in VS Code and read your memory as notes.

6. Test the round trip: edit one line's text, add a new line with no comment, delete one line. Run `ctx vault-sync` again and check each change in the database.

## Check it worked

- `me/profile.md` lists your profile and preference memories. `me/profile.local.md` lists the local-only ones.
- The edited memory's new text is found by `ctx search`. The new line has an id after the second sync. The deleted one is `archived`.
- `git -C ~/context-vault log` shows a "ctx sync" commit, and `git status` there doesn't list `.local.md` files.

## If it breaks

- **Every memory got archived.** The regex didn't match your lines, so it thought the file was empty. Test `LINE.match(...)` on one line in a Python shell. (This is why the code skips groups with no lines at all.)
- **Duplicates appear after sync.** A comment was damaged during editing, so the line looked new. Keep comments intact when editing.

## Commit and log

Commit with "day 16: markdown vault with two-way sync". Log question: what would go wrong if `render` ran *before* `import_edits`?
