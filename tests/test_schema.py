"""Schema round-trip and privacy-invariant tests (Phase 0, task 4)."""

import json

from src.story_bank.schema import (
    Consent,
    Detection,
    DetectionSource,
    PIICategory,
    Provenance,
    RedactionResult,
    Story,
    StoryStatus,
    StoryVariants,
    Testimonial,
)


def _sample_story() -> Story:
    return Story(
        testimonial_id="t-123",
        variants=StoryVariants(
            grant="A grant paragraph.",
            newsletter="A newsletter blurb.",
            social="A social caption.",
        ),
        voice="warm",
        reading_level="grade 8",
        grounding_flags=[],
        status=StoryStatus.APPROVED,
        consent=Consent(obtained=True, source_note="verbal, logged", recorded_by="Sam"),
        provenance=Provenance(
            source_hash="sha256:abc",
            model_version="claude-3-5-sonnet-20241022",
            prompt_version="generate@1.0",
            reviewer="Maria",
        ),
    )


def test_story_json_round_trip():
    story = _sample_story()
    dumped = story.model_dump_json()
    restored = Story.model_validate_json(dumped)
    assert restored == story
    # JSON is valid and parseable.
    assert json.loads(dumped)["status"] == "approved"


def test_testimonial_hash_autocomputed():
    t = Testimonial(source_text="hello world")
    assert t.source_hash.startswith("sha256:")
    assert t.source_hash == Testimonial.compute_hash("hello world")


def test_detection_stores_no_raw_value():
    d = Detection(category=PIICategory.NAME, placeholder="[NAME]", count=2)
    fields = set(Detection.model_fields.keys())
    # Privacy invariant: only category/placeholder/count/source — never a raw value.
    assert fields == {"category", "placeholder", "count", "source"}
    assert d.source == DetectionSource.MODEL


def test_redaction_category_counts_aggregate():
    rr = RedactionResult(
        testimonial_id="t-1",
        redacted_text="[NAME] lives in [CITY]. Call [NAME].",
        detections=[
            Detection(category=PIICategory.NAME, placeholder="[NAME]", count=1),
            Detection(category=PIICategory.NAME, placeholder="[NAME]", count=1),
            Detection(category=PIICategory.CITY, placeholder="[CITY]", count=1),
        ],
    )
    assert rr.category_counts() == {"NAME": 2, "CITY": 1}


def test_publishable_requires_approval_and_consent():
    story = _sample_story()
    assert story.is_publishable() is True

    story.status = StoryStatus.IN_REVIEW
    assert story.is_publishable() is False

    story.status = StoryStatus.APPROVED
    story.consent = None
    assert story.is_publishable() is False
