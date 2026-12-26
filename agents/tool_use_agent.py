"""
tool_use_agent.py

The "action" specialist agent. Given a query the orchestrator classified as
needing live data, this agent decides WHICH ERP endpoint answers it, calls
it over HTTP for the logged-in student's ID, and asks the LLM to turn the
raw JSON into a plain-language answer.

Requires the ERP API to be running (ERP_BASE_URL in .env, default
http://localhost:8000):
    uvicorn api.mock_erp:app --port 8000
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.append(str(Path(__file__).resolve().parent))
from llm_gateway import call_llm, is_stub  # noqa: E402

load_dotenv()

BASE_URL = os.getenv("ERP_BASE_URL", "http://localhost:8000").rstrip("/")
# Used by scripts/tests and by accounts that haven't been linked yet when
# DEMO_STUDENT_FALLBACK=true. Real users get their own student_id.
DEFAULT_STUDENT_ID = os.getenv("DEFAULT_STUDENT_ID", "STU001")

# Checked in order - the first endpoint whose keywords match wins, so the
# more specific ones (eligibility, results) come before broad ones.
ENDPOINT_KEYWORDS = {
    "/students/{id}/eligibility": ["eligible", "eligibility", "detained", "detention",
                                   "condonation", "condone", "shortage", "sit for the exam",
                                   "take the exam"],
    "/students/{id}/results": ["result", "marks", "mark ", "grade", "score", "passed", "failed"],
    "/students/{id}/fees": ["fee", "fees", "payment", "dues", "balance", "paid"],
    "/students/{id}/next-class": ["next class", "next lecture", "class today", "classes today",
                                  "timetable today", "my timetable", "my schedule", "lecture today"],
    "/students/{id}/attendance": ["attendance", "present", "absent", "bunk"],
    "/students/{id}": ["my details", "my profile", "my name", "my student id", "who am i"],
}

SYSTEM_PROMPT = (
    "You are Campus AI Copilot's live-data assistant. You've been given raw "
    "JSON data fetched from the college ERP system for the student who is "
    "asking. Turn it into a short, clear, plain-language answer to their "
    "question. State the data as fact - don't hedge or say 'according to the "
    "data'. Use a small bullet list when listing several subjects."
)


def _pick_endpoint(query: str) -> str | None:
    """Returns the endpoint template matching the query's keywords, or None."""
    lowered = f"{query.lower()} "
    for endpoint, keywords in ENDPOINT_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return endpoint
    return None


def fetch_live_data(query: str, student_id: str | None = DEFAULT_STUDENT_ID) -> dict:
    """
    Picks the right endpoint and fetches raw data - no LLM call. The
    coordinator reuses this so "both" queries don't pay for an extra LLM call.
    Returns {"endpoint_called", "raw_data", "error", "status_code"}.
    """
    endpoint_template = _pick_endpoint(query)
    if endpoint_template is None:
        return {"endpoint_called": None, "raw_data": None, "error": "no matching endpoint",
                "status_code": None}
    if not student_id:
        return {"endpoint_called": endpoint_template, "raw_data": None,
                "error": "account not linked to a student ID", "status_code": None}

    url = BASE_URL + endpoint_template.format(id=student_id)
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        return {"endpoint_called": endpoint_template, "raw_data": response.json(),
                "error": None, "status_code": response.status_code}
    except requests.exceptions.HTTPError as e:
        return {"endpoint_called": endpoint_template, "raw_data": None, "error": str(e),
                "status_code": e.response.status_code if e.response is not None else None}
    except requests.exceptions.RequestException as e:
        return {"endpoint_called": endpoint_template, "raw_data": None, "error": str(e),
                "status_code": None}


def describe_fetch_problem(fetch_result: dict, student_id: str | None) -> str:
    """User-facing explanation for a failed fetch_live_data() call."""
    if fetch_result["endpoint_called"] is None:
        return ("I can see this needs your live data, but I couldn't tell which record to "
                "check. Try asking about your attendance, fees, marks, next class or exam "
                "eligibility.")
    if not student_id:
        return ("Your account isn't linked to a student ID yet, so I can't look up your "
                "personal records. Ask an administrator to add your student ID "
                "(Admin dashboard -> Users).")
    if fetch_result["status_code"] == 404:
        return (f"The ERP system has no record for student ID {student_id}. Please check the "
                "ID linked to your account with an administrator.")
    return ("I couldn't reach the ERP system to look that up right now. "
            f"(Is the ERP API running at {BASE_URL}? Start the demo one with "
            "`uvicorn api.mock_erp:app --port 8000`.)")


def _format_without_llm(data: dict) -> str:
    """Readable fallback when no LLM is configured - still shows the real data."""
    lines = ["Here's what the ERP system shows (no AI model is configured, so this is the raw record):"]
    for key, value in data.items():
        if key == "student_id":
            continue
        if isinstance(value, dict):
            lines.append(f"**{key.replace('_', ' ').title()}**")
            for k, v in value.items():
                if isinstance(v, dict):
                    v = ", ".join(f"{a}: {b}" for a, b in v.items())
                lines.append(f"- {k}: {v}")
        else:
            lines.append(f"- {key.replace('_', ' ')}: {value}")
    return "\n".join(lines)


def handle_action_query(query: str, student_id: str | None = DEFAULT_STUDENT_ID) -> dict:
    """
    Full tool-use pipeline: pick endpoint -> call API -> format answer.
    Returns {"query", "answer", "endpoint_called", "raw_data"}.
    """
    fetch_result = fetch_live_data(query, student_id)

    if fetch_result["raw_data"] is None:
        return {
            "query": query,
            "answer": describe_fetch_problem(fetch_result, student_id),
            "endpoint_called": fetch_result["endpoint_called"],
            "raw_data": None,
            "error": fetch_result["error"],
        }

    data = fetch_result["raw_data"]
    answer = call_llm(f"ERP data:\n{data}\n\nQuestion: {query}", system=SYSTEM_PROMPT)
    if is_stub(answer):
        answer = _format_without_llm(data)

    return {
        "query": query,
        "answer": answer,
        "endpoint_called": fetch_result["endpoint_called"],
        "raw_data": data,
    }


if __name__ == "__main__":
    for q in ["What is my attendance?", "Check my fee status", "When is my next class?"]:
        result = handle_action_query(q)
        print(f"\nQuery: {q}")
        print(f"Endpoint: {result['endpoint_called']}")
        print(f"Answer: {result['answer'][:300]}")
