"""Export + consent-gate tests (Phase 4, tasks 4-5)."""

import json

import pytest

from src.story_bank.export import (
    ConsentError,
    build_export,
    export_json,
    publishable_export_json,
    redaction_summary,
)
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


def _redaction() -> RedactionResult:
    return RedactionResult(
        testimonial_id="t1",
        redacted_text="[NAME] in [CITY].",
        detections=[
            Detection(category=PIICategory.NAME, placeholder="[NAME]", count=2),
            Detection(category=PIICategory.CITY, placeholder="[CITY]", count=1),
        ],
        model_version="m", prompt_version="redact@1.0 / generate@2.0",
        backstop_version="backstop@1.0",
    )


def _story(status=StoryStatus.DRAFT, consent=None) -> Story:
    return Story(
        testimonial_id="t1",
        variants=StoryVariants(grant="g", newsletter="n", social="s"),
        voice="warm", reading_level="grade 8", status=status, consent=consent,
        provenance=Provenance(source_hash="sha256:abc", model_version="m",
                              prompt_version="redact@1.0 / generate@2.0", reviewer="Maria"),
    )


def test_redaction_summary_counts():
    summary = redaction_summary(_redaction())
    assert summary["categories_removed"] == ["CITY", "NAME"]
    assert summary["counts"] == {"NAME": 2, "CITY": 1}


def test_build_export_has_no_raw_pii_and_is_json():
    export = build_export(_story(), _redaction())
    text = json.dumps(export)
    assert "[NAME]" not in text  # variants here are placeholders-free dummy text
    assert export["redaction"]["counts"] == {"NAME": 2, "CITY": 1}
    assert export["provenance"]["source_hash"] == "sha256:abc"
    # Round-trips as valid JSON.
    assert json.loads(export_json(_story(), _redaction()))["voice"] == "warm"


def test_publishable_blocked_without_consent_or_approval():
    # Draft, no consent -> blocked.
    with pytest.raises(ConsentError):
        publishable_export_json(_story(), _redaction())

    # Approved but no consent -> blocked.
    with pytest.raises(ConsentError):
        publishable_export_json(_story(status=StoryStatus.APPROVED), _redaction())

    # Consent but not approved -> blocked.
    consent = Consent(obtained=True, source_note="verbal", recorded_by="Sam")
    with pytest.raises(ConsentError):
        publishable_export_json(_story(status=StoryStatus.IN_REVIEW, consent=consent), _redaction())


def test_publishable_unlocked_with_consent_and_approval():
    consent = Consent(obtained=True, source_note="verbal", recorded_by="Sam")
    story = _story(status=StoryStatus.APPROVED, consent=consent)
    assert story.is_publishable() is True
    data = publishable_export_json(story, _redaction())
    assert json.loads(data)["status"] == "approved"
