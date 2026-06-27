"""Ingest raw testimonial text from a string or a file (PRD Epic A).

M0 supports ``.txt`` and ``.md``. ``.docx`` / ``.pdf`` extraction is added later
(PRD §7.2). Produces a ``Testimonial`` with a computed ``source_hash``.
"""

from __future__ import annotations

from pathlib import Path

from .schema import IngestMethod, Testimonial

SUPPORTED_SUFFIXES = {".txt", ".md"}


def clean_text(raw: str) -> str:
    """Normalize whitespace without altering wording.

    Collapses Windows newlines, trims trailing spaces per line, and strips
    leading/trailing blank lines. Internal blank lines (paragraphs) are kept.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def ingest_text(text: str, *, method: IngestMethod = IngestMethod.PASTE) -> Testimonial:
    cleaned = clean_text(text)
    if not cleaned:
        raise ValueError("Input testimonial is empty.")
    return Testimonial(source_text=cleaned, ingest_method=method)


def ingest_file(path: str | Path) -> Testimonial:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    suffix = p.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(
            f"Unsupported file type '{suffix}'. Supported: {sorted(SUPPORTED_SUFFIXES)}."
        )
    return ingest_text(p.read_text(encoding="utf-8"), method=IngestMethod.UPLOAD)
