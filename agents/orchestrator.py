"""
orchestrator.py

The traffic controller. Every query enters here first:

1. condense_query() rewrites a follow-up ("what about Friday?") into a
   standalone question using recent chat history - only when the query
   looks like a follow-up, and only if a real LLM is configured.
2. classify_intent() decides whether the query is:
     "knowledge" - answered from documents (retrieval agent)
     "action"    - needs the student's live ERP data (tool-use agent)
     "both"      - needs policy text AND live data (coordinator)
     "greeting"  - small talk, answered directly
3. route() dispatches to the right agent and logs a trace (agents/tracing.py).

Intent classification is rule-based on purpose: deterministic, free, fast
and testable without an LLM. The vocabulary for this domain is narrow, and
the rules combine "is the user talking about themselves?" with topic words,
so new phrasings like "I got detained, what can I do?" are still caught.
"""

import os
import re
import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
from retrieval_agent import answer_knowledge_query, prepare_knowledge_prompt  # noqa: E402
from retrieval_agent import SYSTEM_PROMPT as KNOWLEDGE_SYSTEM_PROMPT  # noqa: E402
from tool_use_agent import DEFAULT_STUDENT_ID, handle_action_query  # noqa: E402
from coordinator import handle_both_query  # noqa: E402
from llm_gateway import CALL_STATS, call_llm, is_stub, stream_llm  # noqa: E402
from tracing import trace_query, record_trace  # noqa: E402
import ingest  # noqa: E402  (INDEX_VERSION - changes whenever documents change)

# Live ERP lookups ("what is MY attendance?") are switched off by default so
# the portal answers only from the documents admins upload. Set
# ENABLE_ERP=true in .env (and run api/mock_erp.py) to turn them back on.
ERP_ENABLED = os.getenv("ENABLE_ERP", "false").strip().lower() in {"1", "true", "yes"}

# Explicit phrases that always need policy + live data.
BOTH_KEYWORDS = [
    "appeal my attendance", "appeal my grade", "can i appeal", "eligible for condonation",
    "why was i detained", "readmission after detention", "can i still take the exam",
    "can i still sit for", "will i be detained", "am i detained",
]

# Explicit phrases that need live personal data only.
ACTION_KEYWORDS = [
    "my attendance", "my grade", "my grades", "my fee", "my fees", "check my",
    "what is my", "when is my next class", "my next class", "my next lecture",
    "my timetable today", "my result", "my results", "my marks", "am i eligible",
    "my dues", "my balance", "my profile", "my details",
]

# "Is the user asking about their own situation?"
PERSONAL = re.compile(r"\b(i|i'm|im|my|me|am i)\b")
# Topics where a personal question needs the rule AND the student's numbers.
POLICY_TOPICS = ["appeal", "condonation", "condone", "detained", "detention",
                 "readmi", "revaluation", "shortage", "debarred"]
# Topics that are pure live data when asked about oneself.
LIVE_TOPICS = ["attendance", "fee", "fees", "marks", "result", "grade", "next class",
               "next lecture", "eligible", "dues"]
# Phrases that ask what the RULE is, even when phrased personally
# ("what happens if my attendance is below 75%?") -> documents only.
HYPOTHETICAL = ["what happens if", "what if", "is it possible to", "how do i", "how can i",
                "what is the process", "what is the procedure", "rules for", "policy"]

GREETINGS = {"hi", "hello", "hey", "hii", "good morning", "good afternoon", "good evening",
             "thanks", "thank you", "ok", "okay", "bye"}

# A follow-up either starts like one ("what about Friday?") or is short and
# points back at something with a pronoun ("who teaches it?"). Anything else
# is answered as-is, which saves a whole extra LLM call per question.
FOLLOW_UP_START = re.compile(
    r"^(what about|how about|and|also|same|then|what else|tell me more|more about|explain)\b"
)
FOLLOW_UP_PRONOUN = re.compile(r"\b(it|its|that|this|those|these|they|them|he|she|his|her|him)\b")


def _looks_like_follow_up(query: str) -> bool:
    lowered = query.lower().strip()
    if FOLLOW_UP_START.match(lowered):
        return True
    return len(lowered.split()) <= 10 and bool(FOLLOW_UP_PRONOUN.search(lowered))


def condense_query(query: str, chat_history: list[dict] | None = None) -> str:
    """
    Rewrites a follow-up question to be self-contained using chat history.
    chat_history must contain only PREVIOUS turns (not the current query).
    Returns the original query if there's no history, it doesn't look like
    a follow-up, or no real LLM is configured.
    """
    if not chat_history:
        return query
    lowered = query.lower().strip(" ?!.")
    if lowered in GREETINGS or not _looks_like_follow_up(query):
        return query

    dialogue = "\n".join(
        f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['text'][:600]}"
        for m in chat_history[-6:]
    )
    prompt = (
        "Given the conversation history and the user's latest follow-up "
        "question, rewrite the follow-up into a standalone, self-contained "
        "question. Keep first-person wording (I, my) if the user used it. "
        "Do not answer it and do not add any explanation - return only the "
        "rewritten question.\n\n"
        f"History:\n{dialogue}\n\nFollow-up: {query}\n\nStandalone question:"
    )
    rewritten = call_llm(prompt).strip().strip('"').strip()
    if is_stub(rewritten) or not rewritten or len(rewritten) > max(300, 4 * len(query)):
        return query
    print(f"[orchestrator] Condensed '{query}' -> '{rewritten}'")
    return rewritten


def classify_intent(query: str) -> str:
    """Returns 'greeting', 'both', 'action', or 'knowledge'."""
    lowered = query.lower().strip()
    if lowered.strip(" ?!.") in GREETINGS:
        return "greeting"
    if any(keyword in lowered for keyword in BOTH_KEYWORDS):
        return "both"

    personal = bool(PERSONAL.search(lowered))
    hypothetical = any(h in lowered for h in HYPOTHETICAL)

    if personal and not hypothetical and any(t in lowered for t in POLICY_TOPICS):
        return "both"
    if any(keyword in lowered for keyword in ACTION_KEYWORDS) and not hypothetical:
        return "action"
    if personal and not hypothetical and any(t in lowered for t in LIVE_TOPICS):
        return "action"
    return "knowledge"


GREETING_ANSWER = (
    "Hello! I'm Campus AI Copilot. I can answer questions from your college "
    "documents - notices, circulars, rules, timetable, syllabus and more."
    + (" I can also look up your own attendance, fees, marks and next class."
       if ERP_ENABLED else "")
    + " What would you like to know?"
)


def route(query: str, chat_history: list[dict] | None = None,
          student_id: str | None = DEFAULT_STUDENT_ID) -> dict:
    """
    Dispatches a query to the right agent and returns a uniform result:
    {"intent", "query", "answer", "sources"}. Every call is traced.
    """
    failures_before = CALL_STATS["failures"]
    with trace_query(query) as trace:
        active_query = condense_query(query, chat_history)
        intent = classify_intent(active_query)
        if not ERP_ENABLED and intent in {"action", "both"}:
            intent = "knowledge"

        if intent == "greeting":
            answer, sources = GREETING_ANSWER, []
        elif intent == "both":
            result = handle_both_query(active_query, student_id=student_id)
            answer, sources = result["answer"], result["sources"]
            trace["endpoint"] = result["live_endpoint_called"]
        elif intent == "knowledge":
            result = answer_knowledge_query(active_query)
            answer, sources = result["answer"], result["sources"]
        else:  # action - cites a live system, not a document
            result = handle_action_query(active_query, student_id=student_id)
            answer, sources = result["answer"], []
            trace["endpoint"] = result["endpoint_called"]

        trace.update({
            "condensed_query": active_query if active_query != query else None,
            "intent": intent,
            "sources": sources,
            "student_id": student_id,
            "answer_preview": answer[:300],
            "llm_stub": CALL_STATS["failures"] > failures_before,
        })

    return {"intent": intent, "query": active_query, "answer": answer, "sources": sources}


# ---------------------------------------------------------------- fast path
# Recently answered standalone questions, so the same question asked again
# is instant. Keyed by the index version: any upload/delete starts fresh.
_ANSWER_CACHE: dict[tuple[str, int], dict] = {}
_CACHE_LIMIT = 200


def _cache_key(query: str) -> tuple[str, int]:
    normalized = re.sub(r"[^a-z0-9 ]+", "", query.lower()).strip()
    return re.sub(r"\s+", " ", normalized), ingest.INDEX_VERSION


def route_stream(query: str, chat_history: list[dict] | None = None,
                 student_id: str | None = DEFAULT_STUDENT_ID) -> dict:
    """
    Like route(), but for the chat UI: document answers are returned as a
    generator under "stream" so the first words appear immediately, and
    repeated questions come from a cache. Other intents (greeting, ERP) are
    returned as a finished "answer" string.
    Returns {"intent", "sources", "answer"} or {"intent", "sources", "stream"}.
    """
    active_query = condense_query(query, chat_history)
    intent = classify_intent(active_query)
    if not ERP_ENABLED and intent in {"action", "both"}:
        intent = "knowledge"
    if intent != "knowledge":
        result = route(active_query, student_id=student_id)
        return {"intent": result["intent"], "sources": result["sources"], "answer": result["answer"]}

    key = _cache_key(active_query)
    cached = _ANSWER_CACHE.get(key)
    if cached:
        record_trace({"query": query, "intent": intent, "sources": cached["sources"],
                      "answer_preview": cached["answer"][:300], "cached": True,
                      "latency_seconds": 0.0})
        return {"intent": intent, "sources": cached["sources"], "answer": cached["answer"]}

    start = time.perf_counter()
    prompt, hits = prepare_knowledge_prompt(active_query)
    sources = list(dict.fromkeys(hit["source"] for hit in hits))
    if not hits:
        return {"intent": intent, "sources": [], "answer":
                "I couldn't find anything about that in the college files yet."}

    fallback = ("No AI model is responding right now, so here is the most relevant passage "
                f"I found (from **{hits[0]['source']}**):\n\n{hits[0]['text']}")

    def generate():
        parts, failures_before = [], CALL_STATS["failures"]
        for piece in stream_llm(prompt, system=KNOWLEDGE_SYSTEM_PROMPT, fallback=fallback):
            parts.append(piece)
            yield piece
        answer = "".join(parts)
        llm_failed = CALL_STATS["failures"] > failures_before
        if not llm_failed:
            if len(_ANSWER_CACHE) >= _CACHE_LIMIT:
                _ANSWER_CACHE.pop(next(iter(_ANSWER_CACHE)))
            _ANSWER_CACHE[key] = {"answer": answer, "sources": sources}
        record_trace({"query": query, "intent": intent, "sources": sources,
                      "condensed_query": active_query if active_query != query else None,
                      "answer_preview": answer[:300], "llm_stub": llm_failed,
                      "latency_seconds": round(time.perf_counter() - start, 3)})

    return {"intent": intent, "sources": sources, "stream": generate()}


if __name__ == "__main__":
    for q in ["What is the minimum attendance requirement?", "What is my attendance right now?"]:
        result = route(q)
        print(f"\nQuery: {q}\nIntent: {result['intent']}\nAnswer: {result['answer'][:200]}")
