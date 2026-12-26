"""
phase3_smoke_test.py

Sanity-checks the tool-use agent: does each action query call the RIGHT ERP
endpoint and get real data back? Requires the mock API running:

    uvicorn api.mock_erp:app --port 8000   (terminal 1)
    python eval/phase3_smoke_test.py       (terminal 2)
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "agents"))
from tool_use_agent import handle_action_query  # noqa: E402

TEST_CASES = [
    ("What is my attendance?", "/students/{id}/attendance"),
    ("Check my fee status", "/students/{id}/fees"),
    ("When is my next class?", "/students/{id}/next-class"),
    ("Am I eligible for exams?", "/students/{id}/eligibility"),
    ("What are my in-semester marks?", "/students/{id}/results"),
    ("Show my profile details", "/students/{id}"),
]


def run() -> int:
    correct = 0
    for query, expected_endpoint in TEST_CASES:
        result = handle_action_query(query, student_id="STU001")
        passed = result["endpoint_called"] == expected_endpoint and result["raw_data"] is not None
        correct += passed
        print(f"\n[{'PASS' if passed else 'CHECK'}] Q: {query}")
        print(f"   expected endpoint: {expected_endpoint} | got: {result['endpoint_called']}")
        print(f"   answer: {result['answer'][:120]!r}")

    unknown = handle_action_query("What is my attendance?", student_id="NOPE999")
    unknown_ok = "no record" in unknown["answer"].lower()
    correct += unknown_ok
    print(f"\n[{'PASS' if unknown_ok else 'CHECK'}] Unknown student ID gives a clear message")

    print(f"\n{correct}/{len(TEST_CASES) + 1} tool-use checks passed.")
    print("If answers say 'couldn't reach the ERP system', start the mock API: "
          "uvicorn api.mock_erp:app --port 8000")
    return correct


if __name__ == "__main__":
    run()
