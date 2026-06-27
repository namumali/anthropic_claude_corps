"""Persistence tests (Phase 6, M5) — redacted-only storage + audit log."""

from src.story_bank.schema import (
    Consent,
    Detection,
    PIICategory,
    Provenance,
    RedactionResult,
    Story,
    StoryStatus,
    StoryVariants,
)
from src.story_bank.store import (
    get_audit_log,
    get_story,
    init_db,
    list_stories,
    save_story,
)


def _story() -> Story:
    return Story(
        testimonial_id="t1",
        variants=StoryVariants(grant="g", newsletter="n", social="s"),
        voice="warm", reading_level="grade 8", status=StoryStatus.APPROVED,
        consent=Consent(obtained=True, source_note="verbal", recorded_by="Sam"),
        provenance=Provenance(source_hash="sha256:abc", model_version="m",
                              prompt_version="redact@1.0 / generate@2.0", reviewer="Maria"),
    )


def _redaction() -> RedactionResult:
    return RedactionResult(
        testimonial_id="t1", redacted_text="[NAME] in [CITY].",
        detections=[Detection(category=PIICategory.NAME, placeholder="[NAME]", count=1)],
        model_version="m", prompt_version="redact@1.0", backstop_version="backstop@1.0",
    )


def test_save_get_list_and_audit(tmp_path):
    db = tmp_path / "store.sqlite"
    init_db(db)
    story = _story()
    save_story(story, _redaction(), db_path=db, actor="Maria")

    fetched = get_story(story.id, db_path=db)
    assert fetched["status"] == "approved"
    assert fetched["redaction"]["counts"] == {"NAME": 1}

    rows = list_stories(db_path=db)
    assert len(rows) == 1 and rows[0]["id"] == story.id

    # Update -> audit log records create then update.
    story.status = StoryStatus.REJECTED
    save_story(story, _redaction(), db_path=db, actor="Maria")
    audit = get_audit_log(story.id, db_path=db)
    assert [a["action"] for a in audit] == ["create", "update"]


def test_stored_export_has_no_raw_pii(tmp_path):
    db = tmp_path / "store.sqlite"
    story = _story()
    save_story(story, _redaction(), db_path=db)
    fetched = get_story(story.id, db_path=db)
    blob = str(fetched)
    # Only category-level redaction info and placeholders — no raw source text.
    assert "source_text" not in blob
    assert fetched["provenance"]["source_hash"] == "sha256:abc"


def test_get_missing_returns_none(tmp_path):
    db = tmp_path / "store.sqlite"
    assert get_story("nope", db_path=db) is None
