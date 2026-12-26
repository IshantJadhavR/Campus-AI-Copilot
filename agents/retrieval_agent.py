"""
retrieval_agent.py

The "knowledge" specialist agent. Pulls the most relevant chunks from the
vector store and asks the LLM to answer strictly from that context, with
citations back to the source document.

This agent does NOT decide whether a query needs retrieval - that's the
orchestrator's job. It only knows how to answer a knowledge query.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "rag"))
sys.path.append(str(Path(__file__).resolve().parent))
from retrieve import retrieve  # noqa: E402
from llm_gateway import call_llm, is_stub  # noqa: E402

SYSTEM_PROMPT = (
    "You are Campus AI Copilot's knowledge assistant. Answer the user's "
    "question using ONLY the context passages provided below. If the "
    "context doesn't contain enough information to answer, say so clearly "
    "instead of guessing. Always mention which source document your answer "
    "is based on. Keep answers concise and well formatted."
)


def _build_context_block(hits: list[dict]) -> str:
    """Formats retrieved chunks into a labeled context block the LLM can cite from."""
    return "\n\n---\n\n".join(f"[Source: {hit['source']}]\n{hit['text']}" for hit in hits)


def prepare_knowledge_prompt(query: str, k: int = 4) -> tuple[str, list[dict]]:
    """Retrieve context and build the LLM prompt (used by the streaming chat)."""
    hits = retrieve(query, k=k)
    return f"Context:\n{_build_context_block(hits)}\n\nQuestion: {query}", hits


def answer_knowledge_query(query: str, k: int = 4) -> dict:
    """
    Full knowledge-query pipeline: retrieve -> assemble context -> ask LLM.
    Returns {"query", "answer", "sources", "retrieved_chunks"} - sources are
    the distinct documents used, most relevant first.
    """
    hits = retrieve(query, k=k)

    if not hits:
        return {
            "query": query,
            "answer": "I couldn't find anything relevant in the knowledge base for that question.",
            "sources": [],
            "retrieved_chunks": [],
        }

    prompt = f"Context:\n{_build_context_block(hits)}\n\nQuestion: {query}"
    answer = call_llm(prompt, system=SYSTEM_PROMPT)
    if is_stub(answer):
        # No LLM configured: show the best matching passage instead of a stub.
        answer = (
            "No AI model is configured yet, so here is the most relevant passage I found "
            f"(from **{hits[0]['source']}**):\n\n{hits[0]['text']}"
        )

    return {
        "query": query,
        "answer": answer,
        "sources": list(dict.fromkeys(hit["source"] for hit in hits)),
        "retrieved_chunks": hits,
    }


if __name__ == "__main__":
    result = answer_knowledge_query("What is the minimum attendance requirement?")
    print("Answer:", result["answer"])
    print("Sources:", result["sources"])
