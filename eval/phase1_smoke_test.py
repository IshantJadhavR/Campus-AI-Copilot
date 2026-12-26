"""
phase1_smoke_test.py

Sanity check for retrieval quality: is the right document retrieved as the
top hit for each question? Run after `python rag/ingest.py`:

    python eval/phase1_smoke_test.py

Add a line for each new document you put in data/raw/.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "rag"))
from retrieve import retrieve  # noqa: E402

HANDBOOK = "Students_Handbook.txt"
TIMETABLE = "Final_Year_Computer_Engineering_Timetable.txt"

TEST_QUERIES = [
    ("What is the minimum attendance percentage required?", HANDBOOK),
    ("Under what circumstances can attendance shortage be condoned?", HANDBOOK),
    ("Will my parents be told if my attendance is low?", HANDBOOK),
    ("What happens to students who are detained?", HANDBOOK),
    ("What time is the NLP lecture on Monday?", TIMETABLE),
    ("Who teaches Cryptography & Cyber Security?", TIMETABLE),
    ("Which room is Project Management in on Tuesday?", TIMETABLE),
    ("What is the course code for Applied Algorithms?", TIMETABLE),
]


def run() -> int:
    correct = 0
    for query, expected_source in TEST_QUERIES:
        hits = retrieve(query, k=2)
        top_source = hits[0]["source"] if hits else None
        passed = top_source == expected_source
        correct += passed
        print(f"\n[{'PASS' if passed else 'CHECK'}] Q: {query}")
        print(f"   expected: {expected_source} | top hit: {top_source}")
        if hits:
            print(f"   snippet: {hits[0]['text'][:140]!r}")
    print(f"\n{correct}/{len(TEST_QUERIES)} queries retrieved the expected source as the top hit.")
    return correct


if __name__ == "__main__":
    run()
