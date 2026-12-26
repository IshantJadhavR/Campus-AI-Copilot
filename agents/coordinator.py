"""
coordinator.py

The multi-agent case: queries that need BOTH a policy/regulation document
AND live personal data. Example: "Can I appeal my attendance shortage?"
needs the student's actual attendance (live data) AND the condonation /
detention rules (a regulation document).

Reuses retrieve() from rag/ and fetch_live_data() from tool_use_agent.py,
then makes ONE combined LLM call so the answer is coherent instead of two
answers stapled together.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "rag"))
sys.path.append(str(Path(__file__).resolve().parent))
from retrieve import retrieve  # noqa: E402
from tool_use_agent import (  # noqa: E402
    DEFAULT_STUDENT_ID, _format_without_llm, describe_fetch_problem, fetch_live_data,
)
from llm_gateway import call_llm, is_stub  # noqa: E402

SYSTEM_PROMPT = (
    "You are Campus AI Copilot. You've been given two kinds of information: "
    "(1) policy/regulation passages from institutional documents, and (2) "
    "live personal data for this specific student. Combine both to give one "
    "clear, direct answer - for example, state the student's actual number "
    "AND what the policy says applies to it. Cite the source document for "
    "any policy claim. State the live data as fact, no hedging. If the "
    "policy passages don't cover the question, say so instead of guessing."
)


def handle_both_query(query: str, student_id: str | None = DEFAULT_STUDENT_ID, k: int = 3) -> dict:
    """
    Retrieve policy context + fetch live data -> one combined LLM call.
    Returns {"query", "answer", "sources", "live_endpoint_called"}.
    """
    knowledge_hits = retrieve(query, k=k)
    live_result = fetch_live_data(query, student_id)

    knowledge_context = "\n\n---\n\n".join(
        f"[Source: {hit['source']}]\n{hit['text']}" for hit in knowledge_hits
    ) or "(no relevant policy passages found)"

    if live_result["raw_data"] is not None:
        live_context = str(live_result["raw_data"])
    else:
        live_context = f"(live data unavailable: {describe_fetch_problem(live_result, student_id)})"

    prompt = (
        f"Policy/regulation context:\n{knowledge_context}\n\n"
        f"Live student data:\n{live_context}\n\n"
        f"Question: {query}"
    )
    answer = call_llm(prompt, system=SYSTEM_PROMPT)

    if is_stub(answer):
        parts = []
        if live_result["raw_data"] is not None:
            parts.append(_format_without_llm(live_result["raw_data"]))
        else:
            parts.append(describe_fetch_problem(live_result, student_id))
        if knowledge_hits:
            parts.append("**Most relevant policy passage** "
                         f"({knowledge_hits[0]['source']}):\n\n{knowledge_hits[0]['text']}")
        answer = "\n\n".join(parts)

    sources = list(dict.fromkeys(hit["source"] for hit in knowledge_hits))

    return {
        "query": query,
        "answer": answer,
        "sources": sources,
        "live_endpoint_called": live_result["endpoint_called"],
    }


if __name__ == "__main__":
    result = handle_both_query("Can I appeal my attendance shortage?")
    print("Answer:", result["answer"][:400])
    print("Sources:", result["sources"])
    print("Live endpoint:", result["live_endpoint_called"])
