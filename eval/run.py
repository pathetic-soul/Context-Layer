"""Retrieval hit rate over the fixed question set. Usage: uv run python eval/run.py <label>
Appends one row to eval/results.csv (date, label, hits, total). Stores scores only."""
import csv
import datetime
import sys
from pathlib import Path

import httpx
import yaml

HERE = Path(__file__).parent
API = "http://localhost:8765"
questions = yaml.safe_load((HERE / "questions.yaml").read_text())
label = sys.argv[1] if len(sys.argv) > 1 else "run"

hits = 0
for q in questions:
    r = httpx.get(f"{API}/api/search", params={
        "q": q["question"], "scopes": ",".join(q["scopes"]), "max_tier": "local_only", "k": 5}, timeout=60)
    r.raise_for_status()
    text = " ".join(m["text"] for m in r.json()).lower()
    ok = all(word.lower() in text for word in q["expect"])
    hits += ok
    print(("PASS" if ok else "FAIL"), q["id"], q["question"])

score = hits / len(questions)
print(f"\nretrieval hit rate: {hits}/{len(questions)} = {score:.0%}")
with open(HERE / "results.csv", "a", newline="") as f:
    csv.writer(f).writerow([datetime.date.today(), label, hits, len(questions)])
