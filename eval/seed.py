"""Seeds project facts (taken from this repo's own docs) so the question set has answers.
Personal facts are NOT here: add those yourself with `ctx add`. Run once."""
import httpx

API = "http://localhost:8765"
S = "project:context-layer"
FACTS = [
    ("decision", "ctxd keeps raw events and metadata in SQLite and vectors in Qdrant"),
    ("code", "ctxd runs on 127.0.0.1 port 8765 as a systemd user service"),
    ("code", "Embeddings come from the nomic-embed-text model served by Ollama"),
    ("code", "Qdrant runs in Docker on port 6333 with a collection named memories"),
    ("code", "SQLite runs in WAL mode in the file ctx.db inside ctx-data"),
    ("decision", "Search merges keyword and vector results with reciprocal rank fusion"),
    ("decision", "Memories have three privacy tiers: public, private and local_only"),
    ("decision", "Local-only covers secrets, family and personal life, money and documents"),
    ("code", "The core is written in Python with FastAPI and the dashboard in Next.js"),
    ("decision", "The project builds its own thin core and does not use Mem0, Letta or Graphiti"),
    ("code", "The MCP server exposes three tools: context, search and remember"),
    ("decision", "Backups go to a private GitHub repo plus an offline copy"),
    ("decision", "The private repo context-vault holds data and context-layer holds only code"),
    ("code", "Python packages are managed with uv and tests run with pytest"),
    ("decision", "When two memories conflict both are kept and the newer one waits for review"),
    ("code", "The context block is capped at a 600 token budget by default"),
    ("decision", "New ideas are parked with ctx park until the scope freeze ends on 15 December"),
    ("code", "Every search writes a row to the retrievals table with its latency"),
    ("decision", "Raw transcripts are kept forever and never edited"),
]

for kind, text in FACTS:
    r = httpx.post(f"{API}/api/memories", json={"text": text, "kind": kind, "scope": S, "tier": "private"}, timeout=60)
    print(r.status_code, text[:60])
