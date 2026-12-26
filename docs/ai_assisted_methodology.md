# AI-assisted development methodology

## Purpose

This document records how AI assistance (Claude) was used at each stage of building
Campus AI Copilot, so the process is auditable and can be cited directly in the
project report's methodology section. For each phase it records: what was asked of
the AI, what decisions the AI made or proposed, what the student verified or changed,
and why.

The intent is not to hide AI involvement but to demonstrate *directed* use of it -
the student set scope, made architectural decisions, and verified every deliverable
before moving to the next phase, rather than accepting AI output uncritically.

---

## Phase 0 - Foundations

**Goal given to the AI:** Scaffold a working "empty pipe" - a folder structure and a
minimal UI-to-LLM connection - before any RAG or agent logic exists, so later phases
have something to build on rather than starting from zero.

**What the AI proposed:**
- A folder structure separating concerns by phase (`agents/`, `rag/`, `api/`, `ui/`,
  `data/`, `eval/`, `docs/`) rather than by file type, so each future phase has an
  obvious home.
- An `llm_gateway.py` module as the *single* entry point for all model calls, routed
  through LiteLLM, so switching between OpenAI, Gemini, or a local Ollama model later
  requires changing one environment variable (`MODEL_NAME`) rather than editing code
  in every agent.
- A stub fallback inside the gateway: if no provider is configured (no API key, no
  Ollama running), the pipeline returns a clear placeholder response instead of
  crashing. This was a deliberate choice so UI, routing, and RAG work in later phases
  don't get blocked on having a paid API key or a running local model.

**What was verified:**
- Ran `agents/llm_gateway.py` directly after installing dependencies. Confirmed it
  correctly detected the absence of a configured provider (Ollama not running,
  no API key set) and fell back to the stub response rather than raising an
  unhandled exception - see terminal output captured during Phase 0.
- Reviewed the Streamlit `ui/app.py` for scope: intentionally has no RAG or agent
  logic yet, only a chat box wired directly to `call_llm()`, to isolate and confirm
  the UI-to-LLM wire before adding complexity on top of it.

**Decisions kept as-is:** the phase-based folder layout and the single-gateway
pattern, because both directly reduce coupling for later phases (swapping models,
adding new tools, adding new agents) without touching unrelated code.

**Open items carried into Phase 1:** actual provider credentials (OpenAI/Gemini key
or local Ollama) still need to be added to `.env` before real answers - not required
yet since Phase 1 works on retrieval in isolation, testable without an LLM call.

---

## Phase 1 - RAG knowledge base

**Goal given to the AI:** Build document ingestion (loader -> chunker -> embed
-> vector store) and a standalone `retrieve(query)` function, testable without
any agent framework or LLM call, per the Phase 1 deliverable.

**What the AI proposed:**
- A four-module split (`loader.py`, `chunker.py`, `embeddings.py`, `ingest.py`,
  `retrieve.py`) so each concern (reading files, splitting text, computing
  vectors, storing, querying) can be tested and swapped independently -
  e.g. changing the embedding model later shouldn't require touching the
  chunker or loader.
- Word-count-based chunking with overlap (180 words, 30-word overlap) rather
  than token-based, to avoid an extra tokenizer dependency at this stage.
- Chunk IDs of the form `{filename}::chunk_{n}`, carried through to every
  retrieval result, so citations can always be traced back to an exact
  chunk in an exact source document.
- Since no real institutional documents were available yet, four realistic
  placeholder documents were generated (student handbook, academic
  regulations as an actual PDF, timetable, syllabus) so the pipeline could
  be built and tested against something resembling real content. These are
  meant to be replaced with real files in `data/raw/` without any code
  changes - `loader.py` reads whatever's there.

**What was verified / tested:**
- Ran `loader.py` and confirmed all 4 sample files (including the PDF) were
  read correctly with the expected character counts.
- Ran `ingest.py` end-to-end: 4 documents chunked into 8 chunks, embedded,
  and stored in a persistent ChromaDB collection.
- Built and ran `eval/phase1_smoke_test.py` with 8 hand-written queries, each
  with a known expected source document. Result: 7/8 retrieved the correct
  source as the top hit.

**What was changed, and why:**
- ChromaDB's default embedding model attempts to download weights from an
  external host on first use. In this sandboxed dev environment (restricted
  network egress), that download came back corrupted and blocked the whole
  pipeline before retrieval could even be tested. Rather than accept that
  blocker, embeddings were switched to TF-IDF (scikit-learn), computed
  entirely locally with no network dependency, and passed into ChromaDB as
  precomputed vectors instead of using its auto-embedding.
- This is a disclosed, deliberate trade-off, not a final decision. It was
  the right call to *unblock development* of the rest of the pipeline
  without a dependency on network access, but it's a weaker retrieval
  method than a real embedding model - see the failed test case below.

**Known limitation (from the smoke test):** the query "What time is the Deep
Learning class on Monday?" retrieved the syllabus document instead of the
timetable, because TF-IDF matches on keyword overlap ("Deep Learning"
appears heavily in both documents) rather than semantic meaning, so it
under-weighted the more distinguishing words ("Monday", "time"). This is
exactly the failure mode a transformer-based embedding model (e.g.
sentence-transformers or an API embedding model) would handle better by
understanding query *intent* rather than just word overlap. Documented here
rather than hidden, since it's a legitimate point for the report's
evaluation/limitations section - and a natural candidate for what to
improve first when real network access or infrastructure is available.

**Open items carried into Phase 2:** swap TF-IDF for a proper embedding
model when running outside this sandbox; replace sample documents with real
institutional PDFs; wrap `retrieve()` as a LangChain/CrewAI tool for the
orchestrator agent.

---

## Phase 2 - Orchestrator + retrieval agent

**Goal given to the AI:** Build the orchestrator (routes each query to the
right specialist) and wrap Phase 1's `retrieve()` as a knowledge-answering
agent, so the two exist as a working pair before the tool-use agent
(Phase 3) is added.

**What the AI proposed:**
- `retrieval_agent.py`: retrieves chunks, assembles them into a labeled
  context block, and asks the LLM to answer *only* from that context,
  always naming its source - this is what makes the eventual UI's citations
  possible, and reduces the chance of the model answering from its own
  general knowledge instead of the institution's actual documents.
- `orchestrator.py`: a rule-based (keyword) intent classifier rather than an
  LLM-based one, deciding "knowledge" vs "action" per query.

**Why rule-based classification instead of an LLM call:** three reasons,
recorded here since this is a defensible-but-debatable design choice worth
being ready to explain to a review panel: (1) it's deterministic and
testable without a configured LLM provider, consistent with the
stub-fallback approach from Phase 0; (2) it avoids spending an LLM call on
a decision that a fixed vocabulary handles well in this domain; (3) it's
fast. The trade-off: it won't generalize to phrasings the keyword list
doesn't anticipate (e.g. "how much time until my next lecture" wouldn't
match "when is my next class"). Flagged as a Phase 4 upgrade candidate if
misrouting becomes a real problem during broader testing.

**What was verified / tested:**
- Ran `orchestrator.py` directly: confirmed a knowledge query correctly
  assembled a multi-source context block (3,473 chars) and passed it to the
  LLM gateway, and an action query was correctly identified and returned a
  clear "not built yet" message rather than a wrong or hallucinated answer.
- Ran `eval/phase2_smoke_test.py` with 8 test cases spanning both intents:
  8/8 routing decisions matched expectations.

**Known limitation found during testing:** at `k=4`, retrieval sometimes
pulls in extra, unrelated source documents alongside the correct one (e.g.
a syllabus-only question also returned timetable and regulations chunks).
The *correct* source was present in every test case, so routing itself
isn't broken, but the extra noise could dilute answer quality once a real
LLM is generating responses instead of the stub. Worth tuning `k` down (or
adding a relevance-score cutoff) once real answer quality can be evaluated
in Phase 6.

**Open items carried into Phase 3:** build the tool-use agent + mock ERP
API so "action" intent queries actually do something instead of returning
a placeholder message; revisit whether intent classification needs to move
from rule-based to LLM-based once query variety grows.

---

## Phase 3 - Tool-use agent + mock ERP API

**Goal given to the AI:** Build a mock ERP/LMS backend (since real institutional
system access isn't available during development) and a tool-use agent that
calls it, so "action" queries in the orchestrator stop returning a
placeholder and actually fetch and use live-looking data.

**What the AI proposed:**
- `api/mock_erp.py`: a real FastAPI service (not a fake function - actual
  HTTP endpoints, actual JSON responses, auto-generated docs at `/docs`)
  with four endpoints covering attendance, fees, next class, and exam
  eligibility for one demo student. The eligibility endpoint deliberately
  *derives* its answer from live attendance data plus the 75% policy
  threshold from the Student Handbook (hardcoded here rather than looked
  up), foreshadowing what a real "both intent" query in Phase 4 will do:
  combine a live number with a policy rule.
- `agents/tool_use_agent.py`: a second, narrower keyword classifier separate
  from the orchestrator's - the orchestrator only decides "knowledge vs.
  action", this agent decides *which specific endpoint* answers an action
  query. Keeping these two decisions in separate files means adding a new
  ERP endpoint later only touches this file, not the orchestrator.
- Fails soft, consistent with `llm_gateway.py`'s Phase 0 pattern: if the
  mock API isn't running, the agent returns a clear "couldn't reach the
  ERP system" message with the exact command to fix it, rather than an
  unhandled exception.

**What was verified / tested:**
- Started `api/mock_erp.py` via `uvicorn` and confirmed each endpoint
  returns real JSON over HTTP with `curl`.
- Ran `agents/tool_use_agent.py` directly: confirmed all three tested
  queries picked the correct endpoint AND received real data back from the
  live server (not mocked in-process - an actual network round trip).
- Ran `eval/phase3_smoke_test.py`: 4/4 action queries routed to the correct
  ERP endpoint.
- Ran the full orchestrator with a mix of knowledge and action queries in
  one session, confirming both branches work correctly side by side.

**A process note worth recording:** the first attempt to test this failed
with "connection refused" even though the server had just been confirmed
running - because each sandboxed shell command runs in its own process
tree, so a background server process started in one command doesn't
survive into the next command. Fixed by starting the server and running
tests within the same shell session. Not a code bug, but worth remembering
when running this locally too: the mock API needs to be running in a
separate persistent terminal before testing the tool-use agent or full app.

**Open items carried into Phase 4:** "both" intent queries (needs a document
AND live data in one answer, e.g. "can I appeal my attendance shortage?")
aren't handled yet - `classify_intent()` in the orchestrator only returns
"knowledge" or "action", never both. This is the next real gap to close.

---

## Phase 4 - Multi-agent coordination

**Goal given to the AI:** Handle queries that need BOTH a policy/regulation
document AND live personal data in one answer - e.g. "Can I appeal my
attendance shortage?" needs the student's actual attendance number AND the
appeal procedure. Neither the retrieval agent alone nor the tool-use agent
alone can answer this correctly.

**What the AI proposed:**
- A new `coordinator.py` agent that reuses the *existing* tools rather than
  duplicating logic: `retrieve()` from `rag/` for policy context, and a new
  `fetch_live_data()` helper extracted from `tool_use_agent.py` for live
  data. This required a small refactor of `tool_use_agent.py` - splitting
  the endpoint-fetch step out from the LLM-answer step - so the coordinator
  could reuse the fetch without triggering a second, redundant LLM call.
- A single combined LLM call (not two separate answers stapled together),
  with a system prompt explicitly instructing the model to state the live
  number as fact and cite the policy source for any regulation claim - the
  goal is one coherent answer, not two disconnected paragraphs.
- A new `BOTH_KEYWORDS` list in the orchestrator, checked BEFORE
  `ACTION_KEYWORDS`. This ordering matters: "appeal my attendance shortage"
  contains "my attendance" (an ACTION_KEYWORDS match) but should route to
  "both", not "action" - checking BOTH_KEYWORDS first prevents that
  misroute.

**What was verified / tested:**
- Ran `coordinator.py` directly on "Can I appeal my attendance shortage?":
  confirmed it retrieved 2 relevant policy documents (academic regulations,
  student handbook) AND called the live attendance endpoint, combining both
  into a single 3,959-character prompt.
- Ran `eval/phase4_smoke_test.py` with 4 cases spanning all three intents,
  specifically including a "knowledge" case and an "action" case that each
  contain words overlapping with BOTH_KEYWORDS' domain, to confirm no
  regression - i.e. that adding "both" didn't accidentally start
  over-triggering on ordinary single-intent queries. 4/4 passed, confirming
  intent boundaries stayed clean.

**What this reveals about the rule-based classifier's limits:** `BOTH_KEYWORDS`
is a hand-picked phrase list, same trade-off as Phase 2's `ACTION_KEYWORDS` -
it works for the phrasings tested but a real user typing "I got detained,
what can I do?" wouldn't match any listed phrase and would fall through to
"knowledge" only, missing the live-data half of the answer. This is the
strongest evidence yet (across Phases 2-4) that an LLM-based intent
classifier would generalize meaningfully better than keyword lists - worth
weighing against its cost/latency trade-off before Phase 6 evaluation.

**Open items carried into Phase 5:** the UI still only talks to the raw LLM
gateway (Phase 0 scope) - none of the orchestrator, retrieval, tool-use, or
coordinator work is reachable from the actual chat interface yet. That's
the whole point of Phase 5.

---

## Phase 5 - Full UI

**Goal given to the AI:** Replace the Phase 0 raw LLM pipe in `ui/app.py`
with the real pipeline - every query should now go through the orchestrator
(intent routing -> retrieval / live ERP / both -> cited answer) instead of
talking to the LLM gateway directly.

**What the AI proposed:**
- Swapped the single `call_llm()` import for `route()` from
  `agents/orchestrator.py` - the UI itself stays "dumb" (display + forward),
  all the actual logic lives in the agents layer, unchanged from prior
  phases.
- Added a sidebar showing live system status: which LLM model is configured,
  and whether the mock ERP API is currently reachable (checked with a fast
  1.5s-timeout request on each page load) - so if a demo query fails, the
  reason is visible immediately instead of looking like a broken app.
- Every assistant message now shows which intent it was routed as
  (:books: knowledge / :wrench: action / :link: combined) and an expandable
  source list when documents were cited - making the routing decisions from
  Phases 2-4 visible to whoever's using the app, not just provable in test
  scripts.

**What was verified / tested:**
- Confirmed `ui/app.py` compiles cleanly (`py_compile`).
- Started the mock ERP and Streamlit together and confirmed both serve
  successfully (HTTP 200) with a clean startup log (no script exceptions).
- Independently verified the exact import pattern and `route()` calls the
  UI relies on (`from agents.orchestrator import route`, called with both a
  knowledge-type and an action-type query) work correctly outside of
  Streamlit, since curling a Streamlit page's initial HTML doesn't execute
  the script's Python logic the way an actual browser session with a live
  websocket connection would - the initial HTML load and the script
  execution are different things, so this separate check was necessary to
  actually confirm correctness, not just that the process started.

**A repeated process note:** hit the same "background process doesn't
survive between shell commands" issue as Phase 3, plus a new variant of it -
backgrounding a `cd && command` sequence with `&` runs the `cd` in a
subshell that doesn't affect the parent shell's working directory for
whatever comes after, so a later background command using a relative path
failed with "file does not exist" even though the `cd` had "run
successfully" moments earlier. Fixed by wrapping each backgrounded command
in `bash -c "cd ... && ..."` so the directory change is scoped correctly
inside each individual subshell. Recorded here because it's a real gotcha
worth remembering for local development too, not just this sandbox: always
`cd` inside the same command you're backgrounding, don't rely on a shell's
working directory persisting across `&`.

**Open items carried into Phase 6:** no observability yet - there's no
record of which intent a query took, how long retrieval or the LLM call
took, or how a real user's query got answered. That's Phase 6's job
(Langfuse tracing + a proper evaluation set).

---

## Phase 6 - Observability & evaluation

**Goal given to the AI:** Build the evaluation metrics the project brief
calls for (retrieval accuracy, response quality, latency, user satisfaction)
plus Langfuse-based observability, per the recommended tools list.

**What the AI proposed:**
- `agents/tracing.py`: a local JSON-lines trace log as the *primary*,
  always-on observability layer, with Langfuse wired in as an optional
  addition on top - mirroring every trace to Langfuse's dashboard only if
  `LANGFUSE_PUBLIC_KEY`/`SECRET_KEY` are set, failing soft otherwise. This
  follows the same pattern as every other external dependency in this
  project (`llm_gateway.py`'s stub, `tool_use_agent.py`'s ERP fallback):
  don't let an unconfigured or unreachable external service block the
  pipeline.
- `eval/full_evaluation.py`: a 22-query test set spanning all three intents,
  computing routing accuracy and retrieval accuracy automatically, plus
  latency statistics pulled from the trace log, saved as both a CSV (raw
  per-query results) and a markdown summary (report-ready).

**Disclosed limitation - Langfuse could not be verified end-to-end:** this
development sandbox has restricted network egress with no route to
`cloud.langfuse.com`, so the Langfuse dashboard integration is implemented
and will activate automatically once real credentials + network access are
available, but was not actually confirmed against a live dashboard. What
WAS verified is the local trace log, which is what the evaluation script
actually reads - so the accuracy/latency numbers reported below are real
and independently confirmed, even though the Langfuse mirror is unverified.
Recorded here rather than glossed over, since claiming full Langfuse
verification would be inaccurate.

**What was verified / tested - first run:**
- 22 test queries: **90.9% routing accuracy**, **92.9% retrieval accuracy**
  (14 checks), mean latency 0.120s.
- Two genuine failures surfaced, not simulated:
  1. "What happens if my attendance is between 65% and 75%?" - a clear
     policy question - was misrouted to "action" because it contains "my
     attendance," which matches `ACTION_KEYWORDS`. This is the exact
     keyword-classifier limitation already flagged in Phase 2's
     methodology entry, now confirmed with concrete evidence rather than
     just predicted.
  2. "What time is my next lecture?" was misrouted to "knowledge" because
     of an inconsistency between two independently maintained keyword
     lists: `tool_use_agent.py`'s `ENDPOINT_KEYWORDS` included "next
     lecture" as a valid phrase, but `orchestrator.py`'s `ACTION_KEYWORDS`
     never got the matching entry - so the query never reached the
     tool-use agent at all. A real bug, not a fundamental limitation.

**What was fixed:** added "next lecture" and "next class" to
`ACTION_KEYWORDS` to close the gap with `ENDPOINT_KEYWORDS`. Re-ran the
same 22-query evaluation: **routing accuracy improved from 90.9% to
95.5%**, confirming the fix. Failure #1 (the attendance-range question) was
deliberately left as-is rather than patched with another one-off keyword,
since patching individual phrases doesn't address the root cause - it's
the strongest evidence yet for the Phase 2/4 open item of moving to
LLM-based intent classification, which is now the clear top priority if
routing accuracy needs to improve further.

**Honesty note on latency:** with no real LLM provider configured, every
LLM call fails a local Ollama connection attempt before falling back to
the stub, so measured latency (mean 0.120s) reflects that failed
connection, not real model inference time. This caveat is embedded
directly in `phase6_summary.md`'s output so it can't be accidentally
misquoted in the report. Re-run `full_evaluation.py` once a real provider
key is added for meaningful latency numbers.

**Open item, not simulated:** response quality (is the generated answer
actually good?) and user satisfaction both require either a real LLM +
manual/LLM-as-judge scoring, or real people trying the app - neither can be
honestly faked with a stub LLM. Flagged clearly in the eval script's output
rather than fabricating a plausible-looking score.

**Open items carried into Phase 7:** none of this evaluation work changes
deployment - Docker packaging is still needed so the whole stack (UI + mock
ERP + vector index) can be started with one command.

---

## Completion pass - fixes found while auditing Phases 0-6

**Goal given to the AI:** audit the whole repository, find what is broken or
unfinished, and finish it.

**Problems found (all verified by running the code, not assumed):**
1. `rag/embeddings.py` was missing. `ingest.py` and `retrieve.py` both
   imported from it, so building the index failed and every knowledge
   question in the UI returned "could not search the knowledge base".
2. Follow-up rewriting (`condense_query`) used the LLM's reply as the new
   query even when that reply was the no-LLM stub. From the second message
   on, the "question" became `[STUB RESPONSE...]`. The UI also passed the
   current message inside the history.
3. `tracing.trace_query()` was never called by `route()`, so the trace log
   stayed empty and `full_evaluation.py` crashed formatting `None` latency.
   The installed Langfuse (v4) also no longer has the v2 `client.trace()` call.
4. Every eval script expected four sample documents that are no longer in
   `data/raw/` (only the real handbook and timetable remain).
5. Logged-in accounts were not linked to ERP records; every personal
   question answered for `STU001`.
6. Data paths were relative, so scripts only worked from the project root.

**What was changed:**
- New `rag/embeddings.py`: semantic embeddings with `BAAI/bge-small-en-v1.5`
  (sentence-transformers, local, no API key), with the bge query instruction.
  It has an automatic offline keyword (hashing) fallback. The backend used
  to build an index is stored on the Chroma collection and reused for
  queries, so the two can never get out of sync. The collection uses cosine distance.
- New `rag/paths.py` (absolute paths) and a line- and heading-aware chunker:
  timetable rows stay whole, each weekday becomes its own chunk, and chunks
  that continue a section are prefixed with its heading.
- `loader.py` also reads `.docx` (including tables) and `.md`, and skips
  unreadable files instead of aborting.
- Orchestrator: follow-up rewriting only runs for follow-up-looking queries
  and is skipped when no LLM answers. Intent rules now combine "is the user
  asking about themselves?" with topic words, and treat hypothetical rule
  questions ("what happens if my attendance...") as knowledge questions.
  This fixes the failure Phase 6 left open. Added a greeting intent and
  wired tracing into every `route()` call. Tracing was moved to the Langfuse
  v3+ `start_observation` API.
- Without a working LLM, answers now show the best matching passage / the
  raw ERP record instead of a stub message, so the app is usable in a demo
  even if the free-tier quota runs out.

**Verified:** all four smoke tests pass (8/8, 9/9, 7/7, 7/7). The full
evaluation reports **100% routing accuracy** and **100% retrieval accuracy
(top-1 100%)** on 22 queries over the real documents. Tested with the offline
fallback embeddings in the build sandbox; the semantic model is used
automatically on a machine where it can be downloaded.

## Role-based application (accounts, admin console, feedback)

**Goal:** turn the single-user demo into an app with student and administrator
roles, with administrators managing the knowledge base.

**What was built:**
- `app_core/`: SQLAlchemy models for users, documents, feedback and audit
  logs. Passwords are hashed with bcrypt (minimum 10 characters). PostgreSQL
  is used via `DATABASE_URL`, with an automatic SQLite fallback when it is
  unset. `create_all_tables()` also adds new columns to existing tables, so
  older databases upgrade in place.
- Accounts carry a `student_id` linking them to the ERP. Students set it at
  registration or under *My account*; admins can edit it under *Users*.
  Unlinked or unknown IDs get a clear message instead of someone else's data.
- `app_core/documents.py` + Admin → Documents: upload (PDF/DOCX/TXT/MD, 25 MB
  limit), replace with a new version, re-index, deactivate/activate, delete,
  and full rebuild. Every action updates the database row, the vector index
  and the audit log. Failed indexing (for example, a scanned PDF) is recorded
  on the document with the error.
- Students rate each answer 👍/👎 (with an optional comment on 👎). Admin →
  *Feedback & audit* shows the helpful rate overall and by intent, with a
  CSV export. `full_evaluation.py` now reports this as the **user
  satisfaction** metric, closing the Phase 6 open item.
- The mock ERP was updated to the real semester's subjects and three demo
  students with different profiles: `STU001` mixed, `STU002` fees pending,
  `STU003` at detention risk. It gained marks and profile endpoints, and
  next-class is computed from the timetable and the current time.

**Verified:** the UI flows were run in Streamlit's AppTest harness without
errors: register, chat, feedback widget, account, and every admin page. The
document service was tested end to end, including duplicate names, wrong file
types, empty files, deactivation removing the document from search results,
and deletion.

## Phase 7 - Docker deployment

- One image (`Dockerfile`, CPU-only PyTorch to keep it small) runs either the
  app or the mock ERP. `docker-compose.yml` runs PostgreSQL + ERP + app.
  Named volumes hold the database, uploads, the search index and the model
  cache, and `data/raw/` is bind-mounted.
- `scripts/docker_start.py` waits for the database, creates or upgrades the
  tables, creates the first admin from environment variables, builds the
  index on first start, then launches Streamlit.
- **Limitation:** the compose file was validated, but the image was not built
  in the development sandbox (no access to the PyTorch wheel index). Build it
  locally with `docker compose up --build`.

## Phase 8 - Documentation & demo prep

- README rewritten as the single source of truth: architecture, Windows
  setup, Docker, where to put documents, LLM choice (Gemini free tier vs
  paid OpenAI), tests, and limitations. Removed the duplicated sections and
  another machine's paths.
- `env.example` documents every setting. Demo script: sign in as `STU003` and
  ask "Can I appeal my attendance shortage?". The answer combines the
  handbook's 65-75% condonation rule with that student's 58-74% subject
  attendance and shows the source.

---

## Template for subsequent phases

Each phase below should be filled in as it's completed, following the same structure:

### Phase N - [name]
- **Goal given to the AI:**
- **What the AI proposed:**
- **What was verified / tested:**
- **What was changed or rejected, and why:**
- **Open items carried forward:**
