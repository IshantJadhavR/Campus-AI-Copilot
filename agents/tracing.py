"""
tracing.py

Observability layer. Every orchestrator call (agents/orchestrator.py ->
route()) is logged as a local JSON-lines trace record (query, intent,
sources, student, latency, timestamp) in eval/results/traces.jsonl. This
works completely offline and is what eval/full_evaluation.py reads.

Langfuse is an OPTIONAL addition: if LANGFUSE_PUBLIC_KEY and
LANGFUSE_SECRET_KEY are set in .env, each trace is also sent to your
Langfuse dashboard. Uses the Langfuse v3/v4 SDK API (start_observation);
the old v2 client.trace() call no longer exists in the installed version.
Any Langfuse failure is logged and ignored - local logging always happens.
"""

import atexit
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

TRACE_LOG_PATH = Path(__file__).resolve().parent.parent / "eval" / "results" / "traces.jsonl"

_langfuse_client = None
_langfuse_checked = False
_write_lock = threading.Lock()


def _get_langfuse_client():
    """Returns a configured Langfuse client, or None if not configured/unavailable."""
    global _langfuse_client, _langfuse_checked
    if _langfuse_checked:
        return _langfuse_client
    _langfuse_checked = True

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    if not public_key or not secret_key:
        return None

    try:
        from langfuse import Langfuse

        _langfuse_client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        )
        atexit.register(_flush_langfuse)
    except Exception as e:
        print(f"[tracing] Langfuse unavailable, continuing with local logging only: {e}")
        _langfuse_client = None

    return _langfuse_client


def _flush_langfuse():
    if _langfuse_client is not None:
        try:
            _langfuse_client.flush()
        except Exception:
            pass


def _log_local(record: dict):
    TRACE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock, open(TRACE_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _send_to_langfuse(record: dict):
    client = _get_langfuse_client()
    if client is None:
        return
    try:
        observation = client.start_observation(
            name="orchestrator_route",
            input=record.get("query"),
            metadata={
                "intent": record.get("intent"),
                "sources": record.get("sources"),
                "student_id": record.get("student_id"),
                "latency_seconds": record.get("latency_seconds"),
                "error": record.get("error"),
            },
        )
        observation.update(output=record.get("answer_preview"))
        observation.end()
    except Exception as e:
        print(f"[tracing] Langfuse send failed, local trace still recorded: {e}")


@contextmanager
def trace_query(query: str):
    """
    Wraps a single orchestrator call and records latency + whatever fields
    the caller sets on the yielded dict:

        with trace_query(query) as t:
            result = do_the_work(query)
            t["intent"] = result["intent"]

    A trace is ALWAYS written locally on exit (even if the wrapped code
    raises), and best-effort mirrored to Langfuse if configured.
    """
    record = {"query": query, "timestamp": time.time()}
    start = time.perf_counter()
    try:
        yield record
    except Exception as e:
        record["error"] = f"{type(e).__name__}: {e}"
        raise
    finally:
        record["latency_seconds"] = round(time.perf_counter() - start, 3)
        try:
            _log_local(record)
        except Exception as e:
            print(f"[tracing] Could not write local trace: {e}")
        _send_to_langfuse(record)


def record_trace(record: dict) -> None:
    """Log an already-finished trace (used by the streaming chat path)."""
    record.setdefault("timestamp", time.time())
    try:
        _log_local(record)
    except Exception as e:
        print(f"[tracing] Could not write local trace: {e}")
    _send_to_langfuse(record)


def load_traces() -> list[dict]:
    """Reads back every locally logged trace - used by the evaluation script."""
    if not TRACE_LOG_PATH.exists():
        return []
    with open(TRACE_LOG_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def clear_traces():
    """Wipes the local trace log - useful before a clean evaluation run."""
    if TRACE_LOG_PATH.exists():
        TRACE_LOG_PATH.unlink()
