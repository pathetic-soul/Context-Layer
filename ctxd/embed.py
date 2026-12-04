import httpx

OLLAMA = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"
DIM = 768


def embed(texts: list[str], mode: str = "document") -> list[list[float]]:
    prefix = "search_document: " if mode == "document" else "search_query: "
    r = httpx.post(
        f"{OLLAMA}/api/embed",
        json={"model": EMBED_MODEL, "input": [prefix + t for t in texts]},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["embeddings"]
