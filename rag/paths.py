"""
paths.py

Absolute locations of every data folder, resolved from this file's position
instead of the current working directory. Before this existed, scripts only
worked when launched from the project root ("data/raw" was a relative path);
now `python rag/ingest.py`, `cd rag && python ingest.py`, Streamlit and Docker
all resolve to the same folders.
"""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

# Put your own college documents here (.txt, .md, .pdf, .docx). They are
# indexed every time `python rag/ingest.py` runs (or "Rebuild index" is
# clicked in the admin dashboard).
RAW_DIR = DATA_DIR / "raw"

# Files uploaded through the admin dashboard are stored here and tracked in
# the `documents` database table. Don't copy files in here by hand - use
# data/raw/ for that.
UPLOAD_DIR = DATA_DIR / "uploads"

# Generated vector index (safe to delete - rebuild with `python rag/ingest.py`).
PERSIST_DIR = DATA_DIR / "processed" / "chroma_db"
