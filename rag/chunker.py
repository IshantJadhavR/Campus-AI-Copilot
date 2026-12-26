"""
chunker.py

Splits document text into overlapping chunks sized for retrieval, and attaches
metadata (source file, chunk index) to each chunk. This metadata is what makes
citations possible - never strip it.

Line-aware: chunks are built from whole lines (so timetable rows, list items
and table rows aren't glued together mid-row), and each chunk is prefixed
with the most recent heading (e.g. "MONDAY", "4.2 Condonation of Shortage")
so a chunk that starts in the middle of a section still says which section
it belongs to.
"""

import re

CHUNK_SIZE_WORDS = 180
CHUNK_OVERLAP_WORDS = 30

_SEPARATOR = re.compile(r"^[\s=\-_*#]{3,}$")
_NUMBERED_HEADING = re.compile(r"^(section\s+)?\d+(\.\d+)*\.?\s+\S")


def _is_heading(line: str) -> bool:
    words = line.split()
    if not words or len(words) > 10:
        return False
    letters = [c for c in line if c.isalpha()]
    if letters and line[0].isalpha() and all(c.isupper() for c in letters):
        return True  # "MONDAY", "COURSE REFERENCE INDEX" (not "03:05 SHORT RECESS")
    return bool(_NUMBERED_HEADING.match(line.lower())) and not line.rstrip().endswith(".")


def _split_long_line(line: str, size: int) -> list[str]:
    words = line.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE_WORDS,
               overlap: int = CHUNK_OVERLAP_WORDS) -> list[str]:
    """Splits one document's text into overlapping, line-aligned chunks."""
    lines = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or _SEPARATOR.match(line):
            continue
        if len(line.split()) > chunk_size:
            lines.extend(_split_long_line(line, chunk_size))
        else:
            lines.append(line)
    if not lines:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    heading = ""
    chunk_heading = ""

    def flush():
        body = "\n".join(current)
        if chunk_heading and not body.startswith(chunk_heading):
            body = f"{chunk_heading}\n{body}"
        chunks.append(body)

    for line in lines:
        n = len(line.split())
        is_heading = _is_heading(line.strip())
        if is_heading and current_words >= 40:
            # start a fresh chunk at each new section (e.g. each weekday)
            flush()
            current, current_words, chunk_heading = [], 0, ""
        elif current and current_words + n > chunk_size:
            flush()
            # carry the last few lines forward as overlap
            carry, carry_words = [], 0
            for prev in reversed(current):
                w = len(prev.split())
                if carry_words + w > overlap:
                    break
                carry.insert(0, prev)
                carry_words += w
            current, current_words = carry, carry_words
            chunk_heading = heading
        if is_heading:
            heading = line.strip()
            if not current:
                chunk_heading = ""
        if not current and not chunk_heading:
            chunk_heading = heading if heading != line.strip() else ""
        current.append(line)
        current_words += n

    if current:
        flush()
    return chunks


def chunk_documents(documents: list[dict]) -> list[dict]:
    """
    Takes loader.load_documents() output and returns a flat list of chunks:
    [{"source": ..., "chunk_id": ..., "text": ...}, ...]
    """
    all_chunks = []
    for doc in documents:
        for i, piece in enumerate(chunk_text(doc["text"])):
            all_chunks.append({
                "source": doc["source"],
                "chunk_id": f"{doc['source']}::chunk_{i}",
                "text": piece,
            })
    return all_chunks


if __name__ == "__main__":
    from loader import load_documents

    docs = load_documents()
    chunks = chunk_documents(docs)
    print(f"{len(docs)} documents -> {len(chunks)} chunks")
    for c in chunks[:3]:
        print(f"\n--- {c['chunk_id']} ---\n{c['text'][:300]}...")
