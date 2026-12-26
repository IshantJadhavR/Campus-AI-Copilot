"""
llm_gateway.py

Single entry point for every LLM call in the app, routed through LiteLLM.
Every agent imports call_llm() from here instead of calling a provider SDK
directly - that's what lets MODEL_NAME in .env swap between OpenAI / Gemini
/ Groq / local Ollama with zero code changes anywhere else.

If no provider is configured (no API key, no Ollama running), call_llm()
falls back to a stub response so the rest of the pipeline (UI, routing,
retrieval) still works and can be tested. Use is_stub() to detect that.
"""

import datetime
import os

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv("MODEL_NAME", "ollama/llama3")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
STUB_PREFIX = "[STUB RESPONSE"

DEFAULT_SYSTEM_PROMPT = "You are Campus AI Copilot, a helpful academic assistant."

# Counts real LLM calls vs. failures (fallback used) - read by tracing/eval.
CALL_STATS = {"calls": 0, "failures": 0}


def _stub_response(prompt: str) -> str:
    """Deterministic placeholder so the pipeline is testable with no LLM configured."""
    return (
        f"{STUB_PREFIX} - no LLM configured yet]\n"
        f"Received prompt ({len(prompt)} chars). "
        "Set MODEL_NAME + an API key (or run Ollama locally) in .env to get real answers."
    )


def is_stub(text: str | None) -> bool:
    """True if a call_llm() result is the no-LLM fallback rather than a real answer."""
    return bool(text) and text.startswith(STUB_PREFIX)


def _temporal_context() -> str:
    now = datetime.datetime.now()
    return (
        "--- DYNAMIC TEMPORAL CONTEXT ---\n"
        f"Current Timestamp: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Today's Day: {now.strftime('%A')}\n"
        "Use this to answer time-relative questions (e.g. 'today', 'tomorrow', "
        "'next week') against the document schedules."
    )


def call_llm(prompt: str, system: str | None = None) -> str:
    """
    Send a prompt to the configured model via LiteLLM.
    Returns the model's text, or a stub if nothing is configured or the call
    fails (no network, bad key, quota exceeded) - loud in logs, soft to users.
    """
    CALL_STATS["calls"] += 1
    try:
        import litellm

        litellm.suppress_debug_info = True  # no "Give Feedback / Get Help" banners
        messages = [
            {"role": "system", "content": f"{system or DEFAULT_SYSTEM_PROMPT}\n\n{_temporal_context()}"},
            {"role": "user", "content": prompt},
        ]
        response = litellm.completion(
            model=MODEL_NAME,
            messages=messages,
            timeout=LLM_TIMEOUT_SECONDS,
        )
        content = response["choices"][0]["message"]["content"]
        if not content:
            raise ValueError("model returned an empty response")
        return content

    except Exception as e:
        CALL_STATS["failures"] += 1
        print(f"[llm_gateway] call_llm failed, falling back to stub: {type(e).__name__}: {e}")
        return _stub_response(prompt)


def stream_llm(prompt: str, system: str | None = None, fallback: str | None = None):
    """
    Like call_llm() but yields the answer piece by piece as the model writes
    it, so the UI can show text immediately. If the model fails before
    sending anything, yields `fallback` (or the stub) instead.
    """
    CALL_STATS["calls"] += 1
    sent_anything = False
    try:
        import litellm

        litellm.suppress_debug_info = True
        messages = [
            {"role": "system", "content": f"{system or DEFAULT_SYSTEM_PROMPT}\n\n{_temporal_context()}"},
            {"role": "user", "content": prompt},
        ]
        response = litellm.completion(model=MODEL_NAME, messages=messages,
                                      timeout=LLM_TIMEOUT_SECONDS, stream=True)
        for chunk in response:
            piece = chunk.choices[0].delta.content or ""
            if piece:
                sent_anything = True
                yield piece
        if not sent_anything:
            raise ValueError("model returned an empty response")
    except Exception as e:
        CALL_STATS["failures"] += 1
        print(f"[llm_gateway] stream_llm failed: {type(e).__name__}: {e}")
        if not sent_anything:
            yield fallback or _stub_response(prompt)


if __name__ == "__main__":
    # Quick manual check: python agents/llm_gateway.py
    print(f"MODEL_NAME = {MODEL_NAME}")
    print(call_llm("Say hello in one sentence."))
