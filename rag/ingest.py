"""
ingest.py

Builds and maintains the ChromaDB vector index.

    python rag/ingest.py          # full rebuild

A full rebuild indexes:
  1. every supported file in data/raw/ (documents you copy in yourself), and
  2. every ACTIVE document uploaded through the admin dashboard (tracked in
     the `documents` database table, files stored in data/uploads/).
If the database isn't configured/reachable, step 2 is skipped with a note
and data/raw/ is still indexed.

The admin dashboard also uses index_file() / remove_source() to add, replace
or remove a single document without rebuilding everything.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent))

import chromadb  # noqa: E402

from chunker import chunk_text  # noqa: E402
from embeddings import active_backend, embed_texts  # noqa: E402
from loader import load_documents, read_file  # noqa: E402
from paths import PERSIST_DIR, RAW_DIR  # noqa: E402

COLLECTION_NAME = "campus_knowledge_base"
BATCH_SIZE = 500

# Bumped on every change to the index - lets the chat's answer cache know
# when documents were added or removed.
INDEX_VERSION = 0
_CLIENT = None


def _bump_version() -> None:
    global INDEX_VERSION
    INDEX_VERSION += 1


def get_client():
    """One shared Chroma client per process (opening it per query is slow)."""
    global _CLIENT
    if _CLIENT is None:
        PERSIST_DIR.mkdir(parents=True, exist_ok=True)
        _CLIENT = chromadb.PersistentClient(path=str(PERSIST_DIR))
    return _CLIENT


def _create_collection(client, backend: str):
    return client.create_collection(
        COLLECTION_NAME,
        embedding_function=None,
        metadata={"hnsw:space": "cosine", "embedding_backend": backend},
    )


def get_collection(create: bool = False):
    """Return the index collection (optionally creating an empty one)."""
    client = get_client()
    try:
        return client.get_collection(COLLECTION_NAME, embedding_function=None)
    except Exception:
        if not create:
            raise
        return _create_collection(client, active_backend())


def _collection_backend(collection) -> str:
    return (collection.metadata or {}).get("embedding_backend") or active_backend()


def _add_text(collection, source: str, text: str, extra_metadata: dict | None = None) -> int:
    pieces = chunk_text(text)
    if not pieces:
        return 0
    backend = _collection_backend(collection)
    metadata = {"source": source, **(extra_metadata or {})}
    for start in range(0, len(pieces), BATCH_SIZE):
        batch = pieces[start:start + BATCH_SIZE]
        collection.add(
            ids=[f"{source}::chunk_{start + i}" for i in range(len(batch))],
            documents=batch,
            metadatas=[dict(metadata) for _ in batch],
            embeddings=embed_texts(batch, backend),
        )
    _bump_version()
    return len(pieces)


def remove_source(source: str) -> None:
    """Delete every chunk that came from one source document."""
    try:
        collection = get_collection()
    except Exception:
        return
    collection.delete(where={"source": source})
    _bump_version()


def indexed_sources() -> dict[str, dict]:
    """{source name: metadata of its first chunk} for everything in the index."""
    try:
        collection = get_collection()
    except Exception:
        return {}
    result = collection.get(include=["metadatas"])
    sources: dict[str, dict] = {}
    for metadata in result["metadatas"] or []:
        sources.setdefault(metadata["source"], metadata)
    return sources


def index_file(file_path: str | Path, source: str, extra_metadata: dict | None = None) -> int:
    """
    (Re-)index one file under the given source name. Existing chunks for that
    source are removed first, so this doubles as "replace". Returns the
    number of chunks indexed; raises ValueError if the file has no text.
    """
    text = read_file(Path(file_path))
    if not text.strip():
        raise ValueError("No extractable text found in this file (is it a scanned image PDF?).")
    collection = get_collection(create=True)
    collection.delete(where={"source": source})
    return _add_text(collection, source, text, extra_metadata)


def _active_uploaded_documents() -> list[tuple[str, Path, int]]:
    """(source name, file path, document id) for every active uploaded document."""
    try:
        from sqlalchemy import select

        from app_core.database import get_session_factory
        from app_core.models import Document, DocumentStatus
    except Exception as error:
        print(f"[ingest] Skipping uploaded documents (app database unavailable: {error})")
        return []

    try:
        from sqlalchemy import inspect

        from app_core.database import get_engine

        if not inspect(get_engine()).has_table("documents"):
            return []  # app database not initialised yet - nothing uploaded
        session = get_session_factory()()
        try:
            docs = session.scalars(
                select(Document).where(Document.status != DocumentStatus.INACTIVE)
            ).all()
            return [(d.file_name, Path(d.storage_path), d.id) for d in docs]
        finally:
            session.close()
    except Exception as error:
        print(f"[ingest] Skipping uploaded documents (could not query database: {error})")
        return []


def build_index(raw_dir: str | Path = RAW_DIR, include_uploads: bool = True) -> dict:
    """Full rebuild. Returns a summary dict (also printed)."""
    client = get_client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    backend = active_backend()
    collection = _create_collection(client, backend)
    _bump_version()

    summary = {"backend": backend, "documents": 0, "chunks": 0, "failed": []}

    for doc in load_documents(raw_dir):
        mtime = (Path(raw_dir) / doc["source"]).stat().st_mtime
        summary["chunks"] += _add_text(collection, doc["source"], doc["text"],
                                       {"origin": "raw", "mtime": mtime})
        summary["documents"] += 1

    if include_uploads:
        for source, path, doc_id in _active_uploaded_documents():
            try:
                text = read_file(path)
                if not text.strip():
                    raise ValueError("no extractable text")
                summary["chunks"] += _add_text(
                    collection, source, text, {"origin": "upload", "document_id": doc_id}
                )
                summary["documents"] += 1
            except Exception as error:
                summary["failed"].append(f"{source}: {error}")

    print(
        f"Indexed {summary['documents']} documents -> {summary['chunks']} chunks "
        f"into '{COLLECTION_NAME}' at {PERSIST_DIR} (embeddings: {backend})"
    )
    for failure in summary["failed"]:
        print(f"  ! failed: {failure}")
    if summary["documents"] == 0:
        print(f"No documents found. Put files in {RAW_DIR} and run this again.")
    return summary


def index_stats() -> dict:
    """Small summary for the admin dashboard."""
    try:
        collection = get_collection()
    except Exception:
        return {"exists": False, "chunks": 0, "backend": None}
    return {
        "exists": True,
        "chunks": collection.count(),
        "backend": (collection.metadata or {}).get("embedding_backend", "unknown"),
    }


if __name__ == "__main__":
    build_index()
