"""
full_evaluation.py

Runs a representative set of test queries through the full orchestrator and
reports routing accuracy, retrieval accuracy, latency and (if students have
rated answers in the app) user satisfaction. Saves raw results as CSV and a
markdown summary in eval/results/, ready to drop into the report.

    uvicorn api.mock_erp:app --port 8000      (terminal 1)
    python eval/full_evaluation.py            (terminal 2)

Expected sources refer to the documents currently in data/raw/. When you
add your own college documents, add a few test queries for them below.

Latency is only meaningful with a real LLM configured in .env - the summary
says so automatically when answers came from the no-LLM fallback.
"""

import csv
import statistics
import os
import sys
from pathlib import Path

os.environ.setdefault("ENABLE_ERP", "true")  # these tests cover the ERP agents too

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "agents"))
sys.path.append(str(ROOT))
from orchestrator import route  # noqa: E402
from tracing import clear_traces, load_traces  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent / "results"
STUDENT_ID = "STU001"

HANDBOOK = "Students_Handbook.txt"
TIMETABLE = "Final_Year_Computer_Engineering_Timetable.txt"

# (query, expected_intent, expected_source_or_None)
TEST_SET = [
    # --- knowledge intent (documents) ---
    ("What is the minimum attendance requirement?", "knowledge", HANDBOOK),
    ("What are the valid reasons for condonation of attendance shortage?", "knowledge", HANDBOOK),
    ("How is attendance calculated for students who register late?", "knowledge", HANDBOOK),
    ("Will parents be informed about low attendance?", "knowledge", HANDBOOK),
    ("What happens to detained students?", "knowledge", HANDBOOK),
    ("What happens if my attendance is between 65% and 75%?", "knowledge", HANDBOOK),
    ("Which subjects are scheduled on Wednesday?", "knowledge", TIMETABLE),
    ("Who teaches Natural Language Processing?", "knowledge", TIMETABLE),
    ("What is the course code for Applied Algorithms?", "knowledge", TIMETABLE),
    ("Where is the BTech Honors AI & ML class held on Monday?", "knowledge", TIMETABLE),
    ("When is the mentor meeting?", "knowledge", TIMETABLE),
    # --- action intent (live ERP data) ---
    ("What is my attendance?", "action", None),
    ("Check my fee status", "action", None),
    ("When is my next class?", "action", None),
    ("Am I eligible for exams?", "action", None),
    ("What is my current fee balance?", "action", None),
    ("What are my in-semester marks?", "action", None),
    ("Show my profile details", "action", None),
    # --- both intent (policy + live data) ---
    ("Can I appeal my attendance shortage?", "both", HANDBOOK),
    ("I got detained, what can I do?", "both", HANDBOOK),
    ("Am I eligible for condonation of my attendance?", "both", HANDBOOK),
    ("Will I be detained this semester?", "both", HANDBOOK),
]


def run_evaluation() -> list[dict]:
    clear_traces()  # clean slate so latency stats reflect only this run
    results = []
    for query, expected_intent, expected_source in TEST_SET:
        result = route(query, student_id=STUDENT_ID)
        results.append({
            "query": query,
            "expected_intent": expected_intent,
            "got_intent": result["intent"],
            "intent_correct": result["intent"] == expected_intent,
            "expected_source": expected_source or "",
            "got_sources": "; ".join(result["sources"]),
            "top_source_correct": bool(result["sources"]) and result["sources"][0] == expected_source
            if expected_source else True,
            "source_correct": expected_source is None or expected_source in result["sources"],
            "answer_preview": result["answer"][:160].replace("\n", " "),
        })
    return results


def user_satisfaction() -> dict | None:
    """Share of 'helpful' ratings students gave in the app (None if no data/DB)."""
    try:
        from sqlalchemy import func, select

        from app_core.database import check_connection, get_session_factory
        from app_core.models import Feedback, FeedbackRating

        if check_connection():
            return None
        session = get_session_factory()()
        try:
            total = session.scalar(select(func.count()).select_from(Feedback)) or 0
            helpful = session.scalar(select(func.count()).select_from(Feedback)
                                     .where(Feedback.rating == FeedbackRating.HELPFUL)) or 0
        finally:
            session.close()
        return {"total": total, "helpful": helpful} if total else None
    except Exception:
        return None


def compute_metrics(results: list[dict]) -> dict:
    n = len(results)
    source_checks = [r for r in results if r["expected_source"]]
    traces = load_traces()
    latencies = [t["latency_seconds"] for t in traces if "latency_seconds" in t]
    by_intent: dict[str, list[float]] = {}
    for t in traces:
        by_intent.setdefault(t.get("intent", "unknown"), []).append(t["latency_seconds"])

    return {
        "n_queries": n,
        "routing_accuracy": sum(r["intent_correct"] for r in results) / n,
        "retrieval_accuracy": (sum(r["source_correct"] for r in source_checks) / len(source_checks)
                               if source_checks else None),
        "top1_accuracy": (sum(r["top_source_correct"] for r in source_checks) / len(source_checks)
                          if source_checks else None),
        "n_retrieval_checks": len(source_checks),
        "latency_mean": statistics.mean(latencies) if latencies else None,
        "latency_median": statistics.median(latencies) if latencies else None,
        "latency_p95": (sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)]
                        if latencies else None),
        "latency_by_intent": {k: round(statistics.mean(v), 3) for k, v in by_intent.items()},
        "llm_stub_used": any(t.get("llm_stub") for t in traces),
        "satisfaction": user_satisfaction(),
    }


def _fmt_seconds(value) -> str:
    return f"{value:.3f}s" if value is not None else "n/a"


def save_results(results: list[dict], metrics: dict):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = RESULTS_DIR / "evaluation_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    md_path = RESULTS_DIR / "evaluation_summary.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Evaluation Summary\n\n")
        f.write(f"- Total test queries: {metrics['n_queries']}\n")
        f.write(f"- **Routing accuracy**: {metrics['routing_accuracy'] * 100:.1f}% "
                "(correct intent: knowledge / action / both)\n")
        if metrics["retrieval_accuracy"] is not None:
            f.write(f"- **Retrieval accuracy**: {metrics['retrieval_accuracy'] * 100:.1f}% "
                    f"(expected document among the cited sources, {metrics['n_retrieval_checks']} "
                    "checks)\n")
            f.write(f"- **Top-1 retrieval accuracy**: {metrics['top1_accuracy'] * 100:.1f}% "
                    "(expected document is the FIRST source)\n")
        f.write(f"- Mean latency: {_fmt_seconds(metrics['latency_mean'])} "
                f"(median {_fmt_seconds(metrics['latency_median'])}, "
                f"p95 {_fmt_seconds(metrics['latency_p95'])})\n")
        f.write("- Latency by intent:\n")
        for intent, lat in metrics["latency_by_intent"].items():
            f.write(f"  - {intent}: {lat}s\n")
        sat = metrics["satisfaction"]
        if sat:
            f.write(f"- **User satisfaction**: {sat['helpful'] / sat['total'] * 100:.1f}% of "
                    f"{sat['total']} in-app ratings were 'helpful'\n")
        else:
            f.write("- User satisfaction: no in-app ratings yet (students rate answers with "
                    "👍/👎 in the chat)\n")

        if metrics["llm_stub_used"]:
            f.write("\n## Caveat: no LLM was responding during this run\n\n"
                    "Some answers used the no-LLM fallback, so latency numbers do NOT reflect "
                    "real model inference. Routing and retrieval accuracy are still valid - "
                    "they don't depend on the LLM. Re-run with a working key in `.env`.\n")

        f.write("\n## Failed cases\n\n")
        failures = [r for r in results if not r["intent_correct"] or not r["source_correct"]]
        if not failures:
            f.write("None - every query passed both routing and retrieval checks.\n")
        for r in failures:
            f.write(f"- **{r['query']}**: expected `{r['expected_intent']}`, got `{r['got_intent']}`")
            if r["expected_source"]:
                f.write(f"; expected `{r['expected_source']}` in [{r['got_sources']}]: "
                        f"{'yes' if r['source_correct'] else 'NO'}")
            f.write("\n")

    return csv_path, md_path


if __name__ == "__main__":
    print(f"Running {len(TEST_SET)} test queries through the orchestrator...\n")
    results = run_evaluation()
    metrics = compute_metrics(results)
    csv_path, md_path = save_results(results, metrics)

    print(f"Routing accuracy:    {metrics['routing_accuracy'] * 100:.1f}%")
    if metrics["retrieval_accuracy"] is not None:
        print(f"Retrieval accuracy:  {metrics['retrieval_accuracy'] * 100:.1f}% "
              f"(top-1: {metrics['top1_accuracy'] * 100:.1f}%, {metrics['n_retrieval_checks']} checks)")
    print(f"Mean latency:        {_fmt_seconds(metrics['latency_mean'])}"
          + ("  (LLM fallback was used - see caveat)" if metrics["llm_stub_used"] else ""))
    for r in results:
        if not r["intent_correct"] or not r["source_correct"]:
            print(f"  FAILED: {r['query']} -> {r['got_intent']} [{r['got_sources']}]")
    print(f"\nSaved: {csv_path}\nSaved: {md_path}")
