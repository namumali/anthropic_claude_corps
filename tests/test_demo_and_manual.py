"""Tests for the offline DemoClient and manual redaction (Phase 4)."""

from src.story_bank.demo import DemoClient
from src.story_bank.ingest import ingest_text
from src.story_bank.pipeline import run_pipeline
from src.story_bank.redact import redact_terms
from src.story_bank.schema import PIICategory


def test_redact_terms_replaces_and_counts():
    text, dets = redact_terms("Call Bob and Bob's manager.", ["Bob"], PIICategory.NAME)
    assert "Bob" not in text
    assert text.count("[NAME]") == 2
    assert dets[0].category == PIICategory.NAME
    assert dets[0].count == 2


def test_redact_terms_missing_term_no_detection():
    text, dets = redact_terms("Nothing here.", ["Zelda"], PIICategory.NAME)
    assert dets == []
    assert text == "Nothing here."


def test_demo_client_full_pipeline_offline():
    testimonial = ingest_text(
        "Reach Jane at jane@example.com or 415-555-0199. She lives at 12 Oak Street."
    )
    result = run_pipeline(testimonial, client=DemoClient())

    # Backstop-driven demo redaction removes structured PII.
    assert "jane@example.com" not in result.redaction.redacted_text
    assert "415-555-0199" not in result.redaction.redacted_text
    assert "12 Oak Street" not in result.redaction.redacted_text

    # All three variants exist and social respects the limit.
    assert result.story.variants.grant
    assert result.story.variants.newsletter
    assert len(result.story.variants.social) <= 280

    # Demo faithfulness reports everything grounded.
    assert result.faithfulness.score == 1.0
