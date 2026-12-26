"""
phase2_smoke_test.py

Sanity-checks the orchestrator's routing: is each query classified as
knowledge / action / both the way a human would expect, and do knowledge
queries cite the right document?

    python eval/phase2_smoke_test.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("ENABLE_ERP", "true")  # these tests cover the ERP agents too

sys.path.append(str(Path(__file__).resolve().parent.parent / "agents"))
from orchestrator import route  # noqa: E402

HANDBOOK = "Students_Handbook.txt"
TIMETABLE = "Final_Year_Computer_Engineering_Timetable.txt"

TEST_CASES = [
    ("What is the minimum attendance requirement?", "knowledge", HANDBOOK),
    ("What is my attendance right now?", "action", None),
    ("Check my fee status", "action", None),
    ("What happens if my attendance is below 75%?", "knowledge", HANDBOOK),
    ("When is my next class?", "action", None),
    ("Which subjects are on Friday?", "knowledge", TIMETABLE),
    ("Who teaches Applied Algorithms?", "knowledge", TIMETABLE),
    ("Am I eligible to appear for the exam?", "action", None),
    ("hello", "greeting", None),
]


def run() -> int:
    correct = 0
    for query, expected_intent, expected_source in TEST_CASES:
        result = route(query)
        intent_ok = result["intent"] == expected_intent
        source_ok = expected_source is None or expected_source in result["sources"]
        passed = intent_ok and source_ok
        correct += passed
        print(f"\n[{'PASS' if passed else 'CHECK'}] Q: {query}")
        print(f"   expected intent: {expected_intent} | got: {result['intent']}")
        if expected_source:
            print(f"   expected source: {expected_source} | got: {result['sources']}")
    print(f"\n{correct}/{len(TEST_CASES)} routing decisions matched expectations.")
    return correct


if __name__ == "__main__":
    run()
