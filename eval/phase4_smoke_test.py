"""
phase4_smoke_test.py

Sanity-checks multi-agent coordination: are queries needing BOTH policy
context and live data classified as "both", and does the coordinator cite a
document AND call a live endpoint? Requires the mock API running:

    uvicorn api.mock_erp:app --port 8000
    python eval/phase4_smoke_test.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("ENABLE_ERP", "true")  # these tests cover the ERP agents too

sys.path.append(str(Path(__file__).resolve().parent.parent / "agents"))
from coordinator import handle_both_query  # noqa: E402
from orchestrator import classify_intent  # noqa: E402

# (query, expected_intent)
ROUTING_CASES = [
    ("Can I appeal my attendance shortage?", "both"),
    ("I got detained, what can I do?", "both"),
    ("Will I be detained this semester?", "both"),
    ("What is my attendance right now?", "action"),           # no policy asked
    ("What is the minimum attendance requirement?", "knowledge"),  # no live data asked
    ("What happens if my attendance is below 65%?", "knowledge"),  # hypothetical rule question
]


def run() -> int:
    correct = 0
    for query, expected in ROUTING_CASES:
        got = classify_intent(query)
        passed = got == expected
        correct += passed
        print(f"[{'PASS' if passed else 'CHECK'}] {query!r}: expected {expected}, got {got}")

    result = handle_both_query("Can I appeal my attendance shortage?", student_id="STU001")
    combined_ok = bool(result["sources"]) and result["live_endpoint_called"] is not None
    correct += combined_ok
    print(f"\n[{'PASS' if combined_ok else 'CHECK'}] Combined query used sources "
          f"{result['sources']} and endpoint {result['live_endpoint_called']}")

    print(f"\n{correct}/{len(ROUTING_CASES) + 1} coordination checks passed.")
    return correct


if __name__ == "__main__":
    run()
