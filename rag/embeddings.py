"""
embeddings.py

Turns text into vectors for the ChromaDB index. Two backends:

1. Semantic (default): a local sentence-transformers model, set by
   EMBEDDING_MODEL in .env (default BAAI/bge-small-en-v1.5). It is
   downloaded once from Hugging Face on first use (~130 MB) and then runs
   fully offline, no API key needed. This matches on MEANING, so "Can I
   skip classes?" finds the attendance policy even without shared words.

2. Hashing fallback: a keyword (TF-IDF style) vectorizer from scikit-learn
   that needs no download at all. Used automatically if the semantic model
   can't be loaded (e.g. no internet on the very first run), or on purpose
   with EMBEDDING_BACKEND=hashing in .env.

The backend used to BUILD an index is stored on the Chroma collection
itself, and retrieve.py always embeds queries with that same backend - so
queries and documents can never end up in different vector spaces.
"""

import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
HASHING_BACKEND = "hashing"

# bge-family models are trained to expect this instruction on QUERIES only
# (not on the documents being searched) - it measurably improves retrieval.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def _load_sentence_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


@lru_cache(maxsize=1)
def _hashing_vectorizer():
    from sklearn.feature_extraction.text import HashingVectorizer

    # Stateless: no fitting or saved vocabulary needed, so ingest and query
    # always agree. 4096 features is plenty for a college-sized corpus.
    return HashingVectorizer(
        n_features=4096,
        ngram_range=(1, 2),
        stop_words="english",
        alternate_sign=False,
        norm="l2",
    )


def active_backend() -> str:
    """Which backend new indexes will be built with."""
    if os.getenv("EMBEDDING_BACKEND", "").strip().lower() == HASHING_BACKEND:
        return HASHING_BACKEND
    try:
        _load_sentence_model()
        return EMBEDDING_MODEL
    except Exception as error:  # no internet on first run, missing package, etc.
        print(
            f"[embeddings] Could not load '{EMBEDDING_MODEL}' ({type(error).__name__}: {error}). "
            "Falling back to keyword (hashing) embeddings."
        )
        return HASHING_BACKEND


def embed_texts(texts: list[str], backend: str) -> list[list[float]]:
    """Embed document chunks with the given backend."""
    if not texts:
        return []
    if backend == HASHING_BACKEND:
        return _hashing_vectorizer().transform(texts).toarray().tolist()
    model = _load_sentence_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()


def embed_query(query: str, backend: str) -> list[float]:
    """Embed a search query with the same backend the index was built with."""
    if backend == HASHING_BACKEND:
        return embed_texts([query], backend)[0]
    text = BGE_QUERY_PREFIX + query if "bge" in backend.lower() else query
    return embed_texts([text], backend)[0]


def fit_and_embed(texts: list[str]) -> list[list[float]]:
    """Backwards-compatible helper: embed with whatever backend is active."""
    return embed_texts(texts, active_backend())
