"""
Create (or upgrade) the Campus AI Copilot database tables.

    python scripts/init_database.py

Safe to run more than once: creates missing tables and adds any columns
introduced by newer versions of the app (e.g. users.student_id).
"""

import sys
from pathlib import Path

# Allow this script to run directly from the project root on Windows/macOS/Linux.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app_core.database import check_connection, create_all_tables, database_label  # noqa: E402


if __name__ == "__main__":
    print(f"Database: {database_label()}")
    error = check_connection()
    if error:
        raise SystemExit(
            f"Could not connect to the database: {error}\n"
            "Check DATABASE_URL in .env and that PostgreSQL is running "
            "(or remove DATABASE_URL to use the local SQLite file instead)."
        )
    changes = create_all_tables()
    for change in changes:
        print(f"  - {change}")
    print("Database tables are ready.")
