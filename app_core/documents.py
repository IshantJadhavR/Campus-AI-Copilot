"""
Admin document management: upload, replace, re-index, (de)activate and
delete knowledge-base documents. Every change is written to the database
(`documents` table), the vector index (rag/ingest.py) and the audit log.

Uploaded files are stored in data/uploads/. Files you copy by hand into
data/raw/ are indexed too, but are managed on disk rather than here.
"""

import re
import sys
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

sys.path.append(str(Path(__file__).resolve().parent.parent / "rag"))

from ingest import (  # noqa: E402
    build_index, index_file, index_stats, indexed_sources, remove_source,
)
from loader import SUPPORTED_EXTENSIONS  # noqa: E402
from paths import RAW_DIR, UPLOAD_DIR  # noqa: E402

from app_core.models import AuditLog, Document, DocumentStatus, User  # noqa: E402

MAX_UPLOAD_MB = 25


def _safe_file_name(name: str) -> str:
    stem, suffix = Path(name).stem, Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", stem).strip(" ._") or "document"
    return f"{stem[:120]}{suffix}"


def _audit(session: Session, admin: User, action: str, document: Document | None, details: str):
    session.add(AuditLog(admin_id=admin.id, document_id=document.id if document else None,
                         action=action, details=details))


def raw_files() -> list[Path]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(p for p in RAW_DIR.iterdir()
                  if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)


def _validate_upload(file_name: str, data: bytes):
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{suffix}'. Allowed: "
                         + ", ".join(sorted(SUPPORTED_EXTENSIONS)))
    if not data:
        raise ValueError("The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File is larger than {MAX_UPLOAD_MB} MB.")


def _index(session: Session, document: Document) -> None:
    """Index one document and record the outcome on its row (commits)."""
    try:
        chunks = index_file(document.storage_path, document.file_name,
                            {"origin": "upload", "document_id": document.id})
        document.status = DocumentStatus.INDEXED
        document.chunk_count = chunks
        document.error_message = None
    except Exception as error:
        remove_source(document.file_name)
        document.status = DocumentStatus.FAILED
        document.chunk_count = 0
        document.error_message = f"{type(error).__name__}: {error}"
    session.commit()


def upload_document(session: Session, admin: User, *, file_name: str, data: bytes,
                    title: str, category: str, academic_year: str | None) -> Document:
    _validate_upload(file_name, data)
    clean_name = _safe_file_name(file_name)
    if session.scalar(select(Document).where(Document.file_name == clean_name)):
        raise ValueError(f"A document named '{clean_name}' already exists. Use 'Replace file' "
                         "on that document to upload a new version.")
    if (RAW_DIR / clean_name).exists():
        raise ValueError(f"'{clean_name}' already exists in data/raw/. Rename the file first.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / clean_name
    path.write_bytes(data)

    document = Document(
        title=title.strip() or Path(clean_name).stem,
        category=category,
        academic_year=(academic_year or "").strip() or None,
        file_name=clean_name,
        storage_path=str(path),
        status=DocumentStatus.PROCESSING,
        version=1,
        uploaded_by_admin_id=admin.id,
    )
    session.add(document)
    session.commit()
    _index(session, document)
    _audit(session, admin, "upload", document,
           f"Uploaded '{document.title}' ({clean_name}) -> {document.status.value}")
    session.commit()
    return document


def replace_document(session: Session, admin: User, document: Document, *,
                     file_name: str, data: bytes) -> Document:
    """Upload a new version of an existing document (same name in the index)."""
    _validate_upload(file_name, data)
    if Path(file_name).suffix.lower() != Path(document.file_name).suffix.lower():
        raise ValueError(f"The replacement must be a {Path(document.file_name).suffix} file.")
    Path(document.storage_path).write_bytes(data)
    document.version += 1
    if document.status != DocumentStatus.INACTIVE:
        _index(session, document)
    _audit(session, admin, "replace", document,
           f"Replaced '{document.title}' with new file '{file_name}' (version {document.version})")
    session.commit()
    return document


def reindex_document(session: Session, admin: User, document: Document) -> Document:
    _index(session, document)
    _audit(session, admin, "reindex", document,
           f"Re-indexed '{document.title}' -> {document.status.value}")
    session.commit()
    return document


def set_document_active(session: Session, admin: User, document: Document, active: bool) -> Document:
    if active:
        _index(session, document)
        action = "activate"
    else:
        remove_source(document.file_name)
        document.status = DocumentStatus.INACTIVE
        action = "deactivate"
    _audit(session, admin, action, document,
           f"{action.title()}d '{document.title}' -> {document.status.value}")
    session.commit()
    return document


def delete_document(session: Session, admin: User, document: Document) -> None:
    title, file_name, doc_id = document.title, document.file_name, document.id
    remove_source(file_name)
    try:
        Path(document.storage_path).unlink(missing_ok=True)
    except OSError:
        pass
    # Keep the audit history but detach it from the row being deleted.
    session.execute(update(AuditLog).where(AuditLog.document_id == doc_id).values(document_id=None))
    session.delete(document)
    _audit(session, admin, "delete", None, f"Deleted document #{doc_id} '{title}' ({file_name})")
    session.commit()


def rebuild_index(session: Session, admin: User) -> dict:
    """Full rebuild (data/raw + active uploads), then refresh every upload's status."""
    summary = build_index()
    failed_names = {item.split(":")[0] for item in summary["failed"]}
    for document in session.scalars(select(Document)).all():
        if document.status == DocumentStatus.INACTIVE:
            continue
        if document.file_name in failed_names:
            document.status = DocumentStatus.FAILED
        else:
            document.status = DocumentStatus.INDEXED
            document.error_message = None
    _audit(session, admin, "rebuild_index", None,
           f"Rebuilt index: {summary['documents']} documents, {summary['chunks']} chunks "
           f"({summary['backend']})")
    session.commit()
    return summary


__all__ = [
    "raw_files", "upload_document", "replace_document", "reindex_document",
    "set_document_active", "delete_document", "rebuild_index", "index_stats",
    "MAX_UPLOAD_MB", "list_all_files", "delete_raw_file", "ensure_index", "sync_raw_folder",
]


# --------------------------------------------------------------------------
# Simple helpers used by the admin portal page
# --------------------------------------------------------------------------
def list_all_files(session: Session) -> list[dict]:
    """Every document the assistant can answer from, newest first."""
    from datetime import datetime

    items = []
    for d in session.scalars(select(Document)).all():
        items.append({
            "kind": "upload", "id": d.id, "name": d.title, "file_name": d.file_name,
            "category": d.category, "added": d.updated_at or d.created_at,
            "ok": d.status == DocumentStatus.INDEXED,
            "error": d.error_message,
        })
    for path in raw_files():
        items.append({
            "kind": "raw", "id": None, "name": path.stem.replace("_", " "),
            "file_name": path.name, "category": "Built-in file",
            "added": datetime.fromtimestamp(path.stat().st_mtime), "ok": True, "error": None,
        })
    items.sort(key=lambda i: i["added"].timestamp() if i["added"] else 0, reverse=True)
    return items


def delete_raw_file(session: Session, admin: User, file_name: str) -> None:
    """Delete a file that was copied into data/raw/ by hand."""
    path = RAW_DIR / Path(file_name).name
    remove_source(path.name)
    path.unlink(missing_ok=True)
    _audit(session, admin, "delete", None, f"Deleted built-in file {path.name}")
    session.commit()


def sync_raw_folder() -> dict:
    """
    Make the index match data/raw/: index files that are new or were changed
    since they were indexed, and forget files that were removed. This is what
    lets you simply copy files into data/raw/ - no command needed.
    """
    indexed = indexed_sources()
    on_disk = {p.name: p for p in raw_files()}
    added, removed, failed = [], [], []
    for name, path in on_disk.items():
        info = indexed.get(name)
        mtime = path.stat().st_mtime
        if info is not None and (info.get("origin") != "raw" or info.get("mtime", 0) >= mtime - 1):
            continue
        try:
            index_file(path, name, {"origin": "raw", "mtime": mtime})
            added.append(name)
        except Exception as error:
            failed.append(f"{name}: {error}")
    for name, info in indexed.items():
        if info.get("origin") == "raw" and name not in on_disk:
            remove_source(name)
            removed.append(name)
    if added or removed:
        print(f"[sync] data/raw: added/updated {added}, removed {removed}")
    for item in failed:
        print(f"[sync] could not read {item}")
    return {"added": added, "removed": removed, "failed": failed}


def ensure_index() -> dict:
    """On start-up: build the index if it's empty, otherwise sync data/raw/."""
    if index_stats()["chunks"] == 0:
        if raw_files() or any(UPLOAD_DIR.glob("*")):
            build_index()
        return {"added": [], "removed": [], "failed": []}
    return sync_raw_folder()
