"""
loader.py

Reads documents and returns raw text plus source metadata.
Supported: .txt, .md, .pdf, .docx. Add a new branch in read_file() to
support another format - nothing else needs to change.
"""

from pathlib import Path

from paths import RAW_DIR

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}


def read_file(file_path: Path) -> str:
    """Return the plain text of one supported file ("" if it has no text)."""
    suffix = file_path.suffix.lower()

    if suffix in {".txt", ".md"}:
        return file_path.read_text(encoding="utf-8", errors="replace")

    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        pages = []
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(f"[page {page_num}]\n{page_text}")
        return "\n\n".join(pages)

    if suffix == ".docx":
        from docx import Document  # python-docx

        doc = Document(str(file_path))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        # Tables (timetables, fee structures) are common in college docs.
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
        return "\n".join(parts)

    raise ValueError(f"Unsupported file type: {suffix}")


def load_documents(raw_dir: str | Path = RAW_DIR) -> list[dict]:
    """
    Returns [{"source": filename, "text": full_text}] for every supported
    file in raw_dir. Unsupported files (e.g. .gitkeep) are skipped; files
    that fail to parse are reported and skipped instead of stopping ingest.
    """
    raw_path = Path(raw_dir)
    raw_path.mkdir(parents=True, exist_ok=True)
    documents = []

    for file_path in sorted(raw_path.iterdir()):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            text = read_file(file_path)
        except Exception as error:
            print(f"[loader] Skipping {file_path.name}: {type(error).__name__}: {error}")
            continue
        if not text.strip():
            print(f"[loader] Skipping {file_path.name}: no extractable text (scanned PDF?)")
            continue
        documents.append({"source": file_path.name, "text": text})

    return documents


if __name__ == "__main__":
    for d in load_documents():
        print(f"{d['source']}: {len(d['text'])} chars")
