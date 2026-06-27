"""Ingest tests (Phase 1, task 2 verify)."""

import pytest

from src.story_bank.config import settings
from src.story_bank.ingest import clean_text, ingest_file, ingest_text
from src.story_bank.schema import IngestMethod, Testimonial


def test_clean_text_normalizes_whitespace():
    raw = "Line one  \r\nLine two\r\n\r\n"
    assert clean_text(raw) == "Line one\nLine two"


def test_ingest_text_computes_hash():
    t = ingest_text("Hello there.")
    assert isinstance(t, Testimonial)
    assert t.source_hash == Testimonial.compute_hash("Hello there.")
    assert t.ingest_method == IngestMethod.PASTE


def test_ingest_text_rejects_empty():
    with pytest.raises(ValueError):
        ingest_text("   \n  ")


def test_ingest_file_sample(tmp_path):
    sample = settings.eval_dataset_dir / "sample1.txt"
    t = ingest_file(sample)
    assert t.ingest_method == IngestMethod.UPLOAD
    assert t.source_hash.startswith("sha256:")
    assert "Maria" in t.source_text


def test_ingest_file_unsupported_type(tmp_path):
    bad = tmp_path / "note.csv"
    bad.write_text("a,b,c")
    with pytest.raises(ValueError):
        ingest_file(bad)


def test_ingest_file_missing():
    with pytest.raises(FileNotFoundError):
        ingest_file("does/not/exist.txt")
