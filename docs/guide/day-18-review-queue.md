# Day 18: the Review queue

Week 3 · planned Wed 2 Dec

**Why today matters.** Since day 14, conflicts have been piling up in a table no one looks at. Today you get a page where you settle each one in a tap: keep the new fact, keep the old one, keep both, or fix the wording.

## Learn first

- **A review action changes two memories at once.** Approving a new fact makes it `active` and marks the old one `superseded`, with `superseded_by` pointing to the new one. History is kept, so you can always see what changed and when.
- **Status lives in two places**, the SQLite row and the Qdrant payload. Always change it through `memories.set_status`, which updates both.
- **Only trusted clients may review.** Reviewing can rewrite your memory. Only the `dashboard` and `cli` keys are allowed.
- **Server actions.** In Next.js, a function marked `"use server"` can be used as a form's `action`. Pressing the button runs that function on the server. No API route or client JavaScript is needed.
- **`revalidatePath`** tells Next.js the page's data changed, so it re-renders with the new list.

## Do it

1. Add the review API to `main.py` (import `HTTPException` from `fastapi`):

```python
REVIEWERS = {"dashboard", "cli"}


def require_reviewer(client: dict = Depends(require_client)) -> dict:
    if client["name"] not in REVIEWERS:
        raise HTTPException(status_code=403, detail="not allowed to review")
    return client


@app.get("/api/review")
def review_list(client: dict = Depends(require_reviewer)):
    conn = db.connect()
    try:
        conflicts = conn.execute("""
            SELECT c.id AS conflict_id, c.reason,
                   a.id AS old_id, a.text AS old_text, a.created_at AS old_at,
                   b.id AS new_id, b.text AS new_text, b.source_agent AS new_from, b.tier AS new_tier
            FROM conflicts c
            JOIN memories a ON a.id = c.existing_id
            JOIN memories b ON b.id = c.candidate_id
            WHERE c.resolved_at IS NULL ORDER BY c.id""").fetchall()
        pending = conn.execute("""
            SELECT * FROM memories WHERE status = 'pending_review'
            AND id NOT IN (SELECT candidate_id FROM conflicts WHERE resolved_at IS NULL)
            ORDER BY created_at""").fetchall()
        return {"conflicts": [dict(r) for r in conflicts], "pending": [dict(r) for r in pending]}
    finally:
        conn.close()


class Decision(BaseModel):
    action: str                  # keep_new | keep_old | keep_both | approve | reject
    text: str | None = None      # optional corrected wording for the new memory
    tier: str | None = None


@app.post("/api/review/{memory_id}")
def review_decide(memory_id: str, d: Decision, client: dict = Depends(require_reviewer)):
    conn = db.connect()
    try:
        current = conn.execute("SELECT text FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if d.text and current and d.text != current["text"]:
            memories.update_text(conn, memory_id, d.text)
        if d.tier:
            memories.set_tier(conn, memory_id, d.tier)
        conflict = conn.execute(
            "SELECT * FROM conflicts WHERE candidate_id = ? AND resolved_at IS NULL", (memory_id,)
        ).fetchone()
        if d.action in ("keep_new", "approve", "keep_both"):
            memories.set_status(conn, memory_id, "active")
        if d.action == "keep_new" and conflict:
            memories.set_status(conn, conflict["existing_id"], "superseded")
            with conn:
                conn.execute("UPDATE memories SET superseded_by = ? WHERE id = ?",
                             (memory_id, conflict["existing_id"]))
        if d.action in ("keep_old", "reject"):
            memories.set_status(conn, memory_id, "archived")
        if conflict:
            with conn:
                conn.execute("""UPDATE conflicts SET resolution = ?,
                    resolved_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?""",
                             (d.action, conflict["id"]))
        return {"ok": True}
    finally:
        conn.close()
```

2. Add `set_tier` to `memories.py`, next to `set_status`:

```python
def set_tier(conn, mid: str, tier: str) -> None:
    if tier not in TIERS:
        raise ValueError(tier)
    with conn:
        conn.execute("UPDATE memories SET tier = ? WHERE id = ?", (tier, mid))
    vectors.set_payload(mid, {"tier": tier})
```

3. Create `dashboard/app/review/page.tsx`:

```tsx
import { revalidatePath } from "next/cache";
import { ctxGet, ctxPost, type Memory } from "@/lib/ctx";

type Conflict = {
  conflict_id: number; reason: string; old_id: string; old_text: string; old_at: string;
  new_id: string; new_text: string; new_from: string | null; new_tier: string;
};

async function decide(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const text = String(formData.get("text") ?? "").trim();
  await ctxPost(`/api/review/${id}`, {
    action: String(formData.get("action")),
    text: text || null,
  });
  revalidatePath("/review");
}

function Buttons({ actions }: { actions: [string, string][] }) {
  return (
    <div className="mt-2 flex gap-2">
      {actions.map(([value, label]) => (
        <button key={value} name="action" value={value} className="rounded border px-2 py-1 text-sm">
          {label}
        </button>
      ))}
    </div>
  );
}

export default async function ReviewPage() {
  const { conflicts, pending } = await ctxGet<{ conflicts: Conflict[]; pending: Memory[] }>("/api/review");
  return (
    <main className="space-y-4">
      <h1 className="text-lg font-semibold">Review ({conflicts.length + pending.length})</h1>
      {conflicts.map((c) => (
        <form key={c.conflict_id} action={decide} className="rounded border p-3">
          <input type="hidden" name="id" value={c.new_id} />
          <p className="text-xs text-gray-500">{c.reason}</p>
          <p className="line-through decoration-gray-300">{c.old_text}</p>
          <textarea name="text" defaultValue={c.new_text} className="mt-1 w-full rounded border p-1" />
          <p className="text-xs text-gray-500">from {c.new_from ?? "?"} · {c.new_tier}</p>
          <Buttons actions={[["keep_new", "Keep new"], ["keep_old", "Keep old"], ["keep_both", "Both"]]} />
        </form>
      ))}
      {pending.map((m) => (
        <form key={m.id} action={decide} className="rounded border p-3">
          <input type="hidden" name="id" value={m.id} />
          <textarea name="text" defaultValue={m.text} className="w-full rounded border p-1" />
          <p className="text-xs text-gray-500">{m.kind} · {m.tier} · from {m.source_agent ?? "?"}</p>
          <Buttons actions={[["approve", "Approve"], ["reject", "Reject"]]} />
        </form>
      ))}
      {conflicts.length + pending.length === 0 && <p>Nothing to review.</p>}
    </main>
  );
}
```

The new memory's text is in an editable box. If you change the wording before pressing a button, the corrected text is saved.

4. Create a conflict on purpose to test with: `ctx add "context-layer's dashboard uses SvelteKit" --kind decision --scope project:context-layer`. That contradicts your Next.js decision, so it should appear in the queue.

## Check it worked

- `/review` shows the SvelteKit conflict with the Next.js fact crossed out above it.
- "Keep old" makes it disappear, and `ctx search "dashboard framework"` still says Next.js.
- Repeat with a real update and press "Keep new": the old memory is `superseded`, with `superseded_by` set, and no longer appears in search.

## If it breaks

- **403 "not allowed to review".** The dashboard's key was created under another name. Check `SELECT name FROM clients;`.
- **The page doesn't update after a click.** `revalidatePath("/review")` is missing, or the path doesn't match the folder name.
- **No conflict appears.** `/api/memories` still calls `create_memory` directly. Switch it to `dedupe.save_candidate` (day 14, step 2).

## Commit and log

Commit with "day 18: review queue API and page". Log question: why keep superseded memories instead of deleting them?
