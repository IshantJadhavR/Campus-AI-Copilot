"""
Container start-up for the Streamlit app (used by docker-compose):

1. waits for the database, creates/upgrades tables
2. creates the first admin from ADMIN_EMAIL / ADMIN_PASSWORD (if set)
3. builds the search index if it doesn't exist yet
4. starts Streamlit
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
sys.path.append(str(ROOT / "rag"))

from app_core.database import check_connection, create_all_tables  # noqa: E402

for attempt in range(30):
    error = check_connection()
    if error is None:
        break
    print(f"[start] waiting for database ({error})")
    time.sleep(2)
else:
    raise SystemExit("[start] database never became reachable")

create_all_tables()

if os.getenv("ADMIN_EMAIL") and os.getenv("ADMIN_PASSWORD"):
    subprocess.run([sys.executable, str(ROOT / "scripts" / "create_admin.py")], check=False)

from ingest import build_index, index_stats  # noqa: E402

if index_stats()["chunks"] == 0:
    print("[start] building search index (first start downloads the embedding model)...")
    build_index()

os.execvp("streamlit", [
    "streamlit", "run", str(ROOT / "ui" / "app.py"),
    "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true",
])
