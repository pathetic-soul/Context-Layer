# Day 21: backups you have actually restored

Week 3 · planned Sat 5 Dec

**Why today matters.** A backup you've never restored is a hope, not a backup. Today you set up nightly encrypted backups to GitHub, a weekly copy on an external disk, and then you prove them by rebuilding everything from scratch.

## Learn first

- **What needs backing up.** The SQLite file is the truth (events, memories, keys, logs). The vault is mostly a readable copy of it. Qdrant does **not** need backing up: it can be rebuilt from SQLite by re-embedding every memory.
- **age** is a small, modern encryption tool. You make a key pair: a **public key** ("recipient") that can lock files, and a **private key** that unlocks them. Anyone may see the public key. The private key never goes online.
- **If you lose the private key, every backup is useless.** Keep two offline copies: a USB stick, and a printed or password-manager copy.
- **SQLite's `.backup` command** makes a consistent copy even while the server is writing. Copying the `.db` file directly can catch it half-written.
- **The 3-2-1 idea:** three copies of your data (laptop, GitHub, disk), on two kinds of storage, one of them somewhere else.

## Do it

1. Install age and make your key:

```bash
sudo apt install -y age
age-keygen -o ~/.config/ctx/age.key
chmod 600 ~/.config/ctx/age.key
age-keygen -y ~/.config/ctx/age.key       # prints your public key, starting age1...
```

Copy `age.key` to a USB stick now, and save its contents in your password manager.

2. Make the collection name configurable, so a restore test can't overwrite your real index. In `vectors.py`:

```python
import os
COLLECTION = os.environ.get("CTX_COLLECTION", "memories")
```

Also make `eval/run.py` read `API = os.environ.get("CTX_API", "http://localhost:8765")`.

3. Add a `reindex` command to `cli.py`, which rebuilds Qdrant from SQLite:

```python
@app.command()
def reindex():
    """Rebuild the vector index from SQLite."""
    from ctxd import db, vectors
    from ctxd.embed import embed
    conn = db.connect()
    if vectors.client.collection_exists(vectors.COLLECTION):
        vectors.client.delete_collection(vectors.COLLECTION)
    vectors.ensure_collection()
    rows = conn.execute("SELECT * FROM memories").fetchall()
    for i in range(0, len(rows), 32):
        batch = rows[i:i + 32]
        for r, v in zip(batch, embed([r["text"] for r in batch])):
            vectors.upsert(r["id"], v, {"scope": r["scope"], "tier": r["tier"],
                                        "status": r["status"], "kind": r["kind"]})
    typer.echo(f"reindexed {len(rows)} memories into {vectors.COLLECTION}")
```

4. Create `scripts/backup.sh` in the repo:

```bash
#!/usr/bin/env bash
set -euo pipefail                       # stop at the first error
VAULT="$HOME/context-vault"
KEY="$HOME/.config/ctx/age.key"
RECIPIENT=$(age-keygen -y "$KEY")

# 1. encrypt every private vault file next to itself
find "$VAULT" -name '*.local.md' -print0 | while IFS= read -r -d '' f; do
  age -r "$RECIPIENT" -o "$f.age" "$f"
done

# 2. consistent database snapshot, encrypted
mkdir -p "$VAULT/backups"
sqlite3 "$HOME/ctx-data/ctx.db" ".backup '/tmp/ctx-backup.db'"
age -r "$RECIPIENT" -o "$VAULT/backups/ctx.db.age" /tmp/ctx-backup.db
rm /tmp/ctx-backup.db

# 3. commit and push (plain .local.md files stay ignored)
git -C "$VAULT" add -A
git -C "$VAULT" commit -qm "backup $(date -I)" || true
git -C "$VAULT" push -q
echo "backup done"
```

```bash
chmod +x scripts/backup.sh
./scripts/backup.sh
```

Open the vault repo on GitHub and check: you see `.local.md.age` files and `backups/ctx.db.age`, but no plain `.local.md` file.

5. Schedule it nightly at 02:00. Make `ctx-backup.service` (`Type=oneshot`, `ExecStart=%h/code/context-layer/scripts/backup.sh`) and `ctx-backup.timer` (`OnCalendar=*-*-* 02:00:00`, `Persistent=true`), exactly like day 19's pair. Enable the timer.

6. Weekly disk copy. Every Sunday, plug in the disk and run (replace `DISK` with its name under `/media/$USER`):

```bash
rsync -a --delete ~/context-vault/ /media/$USER/DISK/ctx-backup/
```

Add it as a recurring reminder on your phone.

7. The restore drill. Pretend the laptop died and rebuild from GitHub alone, in a separate folder and port so nothing real is touched:

```bash
cd /tmp && rm -rf restore && gh repo clone context-vault restore
mkdir -p /tmp/restore-data
age -d -i ~/.config/ctx/age.key -o /tmp/restore-data/ctx.db /tmp/restore/backups/ctx.db.age
cd ~/code/context-layer
export CTX_DATA=/tmp/restore-data CTX_COLLECTION=restore_test
uv run python -m ctxd.cli reindex
uv run uvicorn ctxd.main:app --port 8799 &
sleep 5
CTX_API=http://localhost:8799 uv run python eval/run.py restore-drill
kill %1
unset CTX_DATA CTX_COLLECTION
```

8. Clean up: delete the `restore_test` collection in the Qdrant dashboard and `rm -rf /tmp/restore /tmp/restore-data`.

## Check it worked

- The restore drill's eval score matches your latest score in `eval/results.csv`.
- `systemctl --user list-timers` now shows both the digest and backup timers.
- Your private key exists in two places that are not this laptop.

## If it breaks

- **"no identity matched".** You encrypted with a different key than you're decrypting with. Check `age-keygen -y` prints the same `age1...` both times.
- **The restored server shows 0 memories.** `CTX_DATA` wasn't set in the same shell that started uvicorn.
- **The vault repo grows fast.** Each night adds a full encrypted copy of the database. At a few MB that's fine for months. If it passes about 500 MB, keep only weekly snapshots on GitHub.

## Commit, demo and log

Commit with "day 21: encrypted backups, reindex, restore drill". Saturday demo: the digest on your screen, a conflict resolved in one click, and the restore drill's matching score. Log question: what would you lose if the laptop died one hour before tonight's backup?
