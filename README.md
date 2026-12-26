# Campus AI Copilot

An agentic AI assistant for students and administrators of Sanjivani College of
Engineering. It answers questions from approved college documents (RAG), looks
up a student's own live records from the ERP (tool use), and combines both when
a question needs policy **and** personal data (multi-agent coordination).
Built with LiteLLM, ChromaDB, sentence-transformers, FastAPI, Streamlit and
SQLAlchemy (PostgreSQL / SQLite).

## Status: all phases complete

- [x] Phase 0 - project scaffold, env config, swappable LLM gateway
- [x] Phase 1 - RAG knowledge base (ingestion, chunking, semantic embeddings, retrieval)
- [x] Phase 2 - orchestrator (intent routing) + retrieval agent
- [x] Phase 3 - tool-use agent + mock ERP API
- [x] Phase 4 - multi-agent coordination ("both" intent queries)
- [x] Phase 5 - full UI (chat interface wired into the orchestrator)
- [x] Phase 6 - observability (tracing) & evaluation metrics
- [x] Role-based app - login, student/admin roles, document management, users, feedback, audit log
- [x] Phase 7 - Docker deployment
- [x] Phase 8 - documentation & demo prep

See `docs/ai_assisted_methodology.md` for the phase-by-phase build log, what
was verified, and known limitations.

---

## How it works

```
                     ┌──────────────────────────────┐
  Student question → │ orchestrator.py              │
                     │  1. rewrite follow-ups       │
                     │  2. classify intent          │
                     └──┬───────────┬───────────┬───┘
            knowledge   │    action │      both │
                        ▼           ▼           ▼
          retrieval_agent.py  tool_use_agent.py  coordinator.py
          (ChromaDB search    (calls the ERP API  (does both, one
           over documents)     for THIS student)   combined answer)
                        └───────────┴───────────┘
                                    ▼
                     llm_gateway.py (Gemini / OpenAI / Ollama via LiteLLM)
                                    ▼
                     answer + sources → Streamlit UI → 👍/👎 feedback
```

Every query is traced to `eval/results/traces.jsonl` (and Langfuse if configured).

---

## Run it on Windows (no Docker)

### One-time setup
```powershell
cd C:\Users\purab\Documents\Campus-AI-Copilot-main
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy env.example .env        # then put your API key in .env (see below)
python scripts\init_database.py
python scripts\create_admin.py
python rag\ingest.py
```

- **Database:** if `DATABASE_URL` is set in `.env`, PostgreSQL is used (it must
  be running and the database must exist). If you comment it out, the app uses a
  local SQLite file (`data/campus_app.db`) automatically - no setup needed.
- **First `rag\ingest.py`** downloads the embedding model (~130 MB) once. After
  that it works offline.

### Every time
```powershell
.\venv\Scripts\activate
streamlit run ui\app.py
```
Open http://localhost:8501. The home page has two options:

- **🎓 Student** - sign in (or create an account) and ask questions. Answers come
  from the college files, with the file name shown under each answer.
- **🛠️ Admin** - sign in and **add or delete** college files: notices, circulars,
  timetable, syllabus, rules (PDF, Word, TXT). New files can be asked about
  immediately.

Accounts are managed from the backend only, never on screen:
```powershell
python scripts\create_admin.py     # create an admin, or reset an admin password
python scripts\add_student.py      # create a student, or reset a student password
```

**Optional - personal ERP lookups** ("What is MY attendance?"): off by default.
To demo them, set `ENABLE_ERP=true` in `.env` and also run
`uvicorn api.mock_erp:app --port 8000` in a second terminal.

## Run it with Docker
```bash
docker compose up --build
```
Starts PostgreSQL, the mock ERP (http://localhost:8000/docs) and the app
(http://localhost:8501). An admin account is created from `ADMIN_EMAIL` /
`ADMIN_PASSWORD` (defaults: `admin@college.edu` / `change-me-admin` - change
them in `.env`). Your `.env` API key is passed in automatically and
`data/raw/` is shared with the container.

---

## Adding your college documents

Two ways - both end up in the same search index:

1. **Admin page (recommended):** Admin sign in → *Add new files* → choose one or
   more files → pick a type → *Upload files*. Students can ask about them
   immediately. Files are stored in `data/uploads/`.
2. **Copy files into the folder** `data/raw/` (PDF, DOCX, TXT, MD). The app picks
   them up automatically: when it starts, whenever the admin page is opened,
   and every 30 seconds while students are asking questions. No command needed.
   Removing a file from the folder removes it from answers too.

Every file from either route appears in the admin list and can be deleted there.
Scanned PDFs (images with no text layer) can't be read - use a PDF with
selectable text, or convert it with OCR first.

## Speed

- Answers **stream** word by word, so the first words appear in about a second.
- The same question asked again is answered **instantly** from a cache, which is
  cleared automatically whenever files are added or deleted.
- The search model loads when the app starts, not on the first question.
- Follow-up rewriting (an extra AI call) only happens for real follow-ups like
  "what about Friday?".

## Choosing an LLM

Edit `.env` - set ONE provider's key + `MODEL_NAME`:

| Provider | Cost | `.env` lines |
|---|---|---|
| Google Gemini | free tier | `GEMINI_API_KEY=...` and `MODEL_NAME=gemini/gemini-3.5-flash-lite` |
| OpenAI | paid (min. $5 credit) | `OPENAI_API_KEY=sk-...` and `MODEL_NAME=gpt-4o-mini` |
| Ollama | free, local | `MODEL_NAME=ollama/llama3` |

Restart Streamlit after changing `.env`. Check the key works with
`python agents\llm_gateway.py`. Without a working LLM the app still runs: it
shows the best matching document passage / raw ERP record instead of a
generated answer. The admin dashboard shows whether the LLM is responding.

---

## Tests & evaluation

With the mock ERP running (Terminal 1):
```powershell
python eval\phase1_smoke_test.py     # retrieval: right document found?
python eval\phase2_smoke_test.py     # routing: knowledge / action / both
python eval\phase3_smoke_test.py     # ERP tool use: right endpoint called?
python eval\phase4_smoke_test.py     # multi-agent coordination
python eval\full_evaluation.py       # 22-query metrics suite
```
`full_evaluation.py` writes `eval/results/evaluation_summary.md` and a CSV:
routing accuracy, retrieval accuracy (any-source and top-1), latency (mean,
median, p95) and user satisfaction from in-app 👍/👎 ratings. Current result:
**100% routing accuracy, 100% retrieval accuracy** on the included documents.
Re-run with a working LLM key for meaningful latency numbers. When you add your
own documents, add a few test questions for them to `TEST_SET`.

---

## Project structure

```
Campus-AI-Copilot-main/
├── agents/
│   ├── llm_gateway.py       single swappable LLM entry point (LiteLLM)
│   ├── orchestrator.py      follow-up rewriting + intent routing + tracing
│   ├── retrieval_agent.py   answers from documents, with citations
│   ├── tool_use_agent.py    calls the ERP for the logged-in student
│   ├── coordinator.py       combines policy context + live data
│   └── tracing.py           local trace log + optional Langfuse
├── rag/
│   ├── paths.py             data folder locations
│   ├── loader.py            reads .txt / .md / .pdf / .docx
│   ├── chunker.py           line- and heading-aware overlapping chunks
│   ├── embeddings.py        sentence-transformers (bge-small) + offline fallback
│   ├── ingest.py            builds / updates the ChromaDB index
│   └── retrieve.py          top-k similarity search
├── app_core/
│   ├── database.py          PostgreSQL / SQLite connection + table upgrades
│   ├── models.py            users, documents, feedback, audit logs
│   ├── auth.py              bcrypt passwords, accounts
│   └── documents.py         admin upload / replace / re-index / delete
├── api/mock_erp.py          fake ERP/LMS FastAPI service (3 demo students)
├── ui/app.py                Streamlit portal: Student chat / Admin file manager
├── scripts/
│   ├── init_database.py     create / upgrade tables
│   ├── create_admin.py      create / reset an admin account
│   ├── add_student.py       create / reset a student account
│   └── docker_start.py      container start-up
├── data/
│   ├── raw/                 ← put your own documents here
│   ├── uploads/             files uploaded via the admin dashboard
│   └── processed/           generated search index (safe to delete)
├── eval/                    smoke tests, full evaluation, results/
├── docs/ai_assisted_methodology.md
├── Dockerfile, docker-compose.yml
├── requirements.txt, env.example
└── README.md
```

## Known limitations

- **Intent routing is rule-based** (personal wording + topic words). It's fast,
  free and 100% on the test set, but very unusual phrasings can be misrouted.
- **The ERP is a mock** with three demo students. Point `ERP_BASE_URL` at a real
  ERP and map its responses to the same shapes to go live.
- **Free LLM tiers are rate-limited** (Gemini free tier is roughly 10 requests per
  minute). When the limit is hit, answers fall back to the matching passage.
- **Scanned PDFs need OCR** before upload.
- **Langfuse cloud tracing** uses the v3+ SDK API and is optional; local
  tracing is always on.
