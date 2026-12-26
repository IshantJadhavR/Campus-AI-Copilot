"""
retrieve.py

The one function later phases care about: retrieve(query) -> cited chunks.
Has no agent-framework dependency on purpose, so it stays testable in
isolation.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

from embeddings import embed_query  # noqa: E402
from ingest import get_collection  # noqa: E402


def retrieve(query: str, k: int = 4) -> list[dict]:
    """
    Returns the top-k most relevant chunks for a query, each with its source
    and distance (cosine distance: 0 = identical, lower = more relevant).
    Never drop the source - it's what the answer cites back to the user.
    """
    try:
        collection = get_collection()
    except Exception:
        raise RuntimeError(
            "No index found. Run `python rag/ingest.py` first to build the "
            "knowledge base before calling retrieve()."
        )

    count = collection.count()
    if count == 0:
        return []

    metadata = collection.metadata or {}
    backend = metadata.get("embedding_backend")
    if backend is None:
        raise RuntimeError(
            "The search index was built by an older version of this project. "
            "Run `python rag/ingest.py` once to rebuild it."
        )

    results = collection.query(
        query_embeddings=[embed_query(query, backend)],
        n_results=min(k, count),
    )

    hits = []
    for i in range(len(results["ids"][0])):
        hits.append({
            "chunk_id": results["ids"][0][i],
            "text": results["documents"][0][i],
            "source": results["metadatas"][0][i]["source"],
            "distance": results["distances"][0][i],
        })
    return hits


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "What is the minimum attendance requirement?"
    for hit in retrieve(query):
        print(f"\n[{hit['source']}] (distance={hit['distance']:.3f})")
        print(hit["text"][:250])
