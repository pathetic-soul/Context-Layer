"""Deterministic fake conversation data. Nothing here is real personal data."""
import random

CLIENTS = ["claude-code", "codex", "ollama-proxy", "cursor", "curl"]
USER_LINES = [
    "I prefer tabs over spaces in Go projects",
    "We decided to use SQLite for the raw log",
    "My test laptop has 32 GB of RAM",
    "Remind me that the demo is on Saturday",
    "The staging server runs on port 9000",
    "I like short commit messages in the imperative mood",
]
ASSISTANT_LINES = [
    "Noted. I'll keep that in mind.",
    "Here is a draft of the function you asked for.",
    "That decision is recorded.",
]


def make_events(n_sessions: int = 5, turns: int = 4, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    events = []
    for s in range(n_sessions):
        client = rng.choice(CLIENTS)
        for t in range(turns):
            role = "user" if t % 2 == 0 else "assistant"
            pool = USER_LINES if role == "user" else ASSISTANT_LINES
            events.append({
                "client": client,
                "session_id": f"synthetic-{s}",
                "role": role,
                "content": rng.choice(pool),
                "meta": {"turn": t, "synthetic": True},
            })
    return events
