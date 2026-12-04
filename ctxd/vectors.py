from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, FieldCondition, Filter, MatchAny, MatchValue, PointStruct, VectorParams,
)

from .embed import DIM

client = QdrantClient(url="http://localhost:6333")
COLLECTION = "memories"


def ensure_collection() -> None:
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            COLLECTION, vectors_config=VectorParams(size=DIM, distance=Distance.COSINE)
        )


def upsert(memory_id: str, vector: list[float], payload: dict) -> None:
    client.upsert(COLLECTION, points=[PointStruct(id=memory_id, vector=vector, payload=payload)])


def set_payload(memory_id: str, payload: dict) -> None:
    client.set_payload(COLLECTION, payload=payload, points=[memory_id])


def query(vector, tiers, scopes, limit=20, status="active"):
    flt = Filter(must=[
        FieldCondition(key="tier", match=MatchAny(any=tiers)),
        FieldCondition(key="scope", match=MatchAny(any=scopes)),
        FieldCondition(key="status", match=MatchValue(value=status)),
    ])
    res = client.query_points(COLLECTION, query=vector, query_filter=flt, limit=limit)
    return [(str(p.id), p.score) for p in res.points]
