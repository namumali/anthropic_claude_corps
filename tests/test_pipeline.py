"""Offline end-to-end pipeline test using a fake model client (no API key).

Proves the M0 wiring: ingest -> redact -> generate, with detections reported as
category + count only and a grounded newsletter blurb produced.
"""

import json

from src.story_bank.client import Completion, Usage
from src.story_bank.config import settings
from src.story_bank.ingest import ingest_file
from src.story_bank.pipeline import run_pipeline
from src.story_bank.schema import StoryStatus

REDACTED = (
    "[NAME] first came to the food bank after losing her job at [ORG_SCHOOL]. "
    "She lives at [ADDRESS] in [CITY]. A caseworker reached her at [PHONE]. "
    "[NAME], who is [DOB_AGE], manages [HEALTH]. Reach her at [EMAIL]."
)


class FakeClient:
    """Returns canned JSON depending on which model (task) is requested."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def complete(self, *, prompt, model, system=None, max_tokens=None, temperature=0.0):
        self.calls.append(model)
        if model == settings.redaction_model:
            payload = {
                "redacted_text": REDACTED,
                "detections": [
                    {"category": "NAME", "placeholder": "[NAME]", "count": 2},
                    {"category": "ORG_SCHOOL", "placeholder": "[ORG_SCHOOL]", "count": 1},
                    {"category": "ADDRESS", "placeholder": "[ADDRESS]", "count": 1},
                    {"category": "CITY", "placeholder": "[CITY]", "count": 1},
                    {"category": "PHONE", "placeholder": "[PHONE]", "count": 1},
                    {"category": "DOB_AGE", "placeholder": "[DOB_AGE]", "count": 1},
                    {"category": "HEALTH", "placeholder": "[HEALTH]", "count": 1},
                    {"category": "EMAIL", "placeholder": "[EMAIL]", "count": 1},
                ],
            }
        else:
            payload = {
                "newsletter": (
                    "After losing her job, a neighbor turned to the food bank for help. "
                    "With weekly groceries and a caseworker's support, she found her footing "
                    "again and now volunteers to help others."
                ),
                "grounding_flags": [],
            }
        text = json.dumps(payload)
        return Completion(
            text=text,
            usage=Usage(model=model, input_tokens=10, output_tokens=20, cost_usd=0.0),
        )


def test_pipeline_end_to_end_offline():
    testimonial = ingest_file(settings.eval_dataset_dir / "sample1.txt")
    fake = FakeClient()

    result = run_pipeline(testimonial, voice="warm", reading_level="grade 8", client=fake)

    # Redaction: placeholders present, no obvious raw PII leaked into the report.
    assert "[NAME]" in result.redaction.redacted_text
    assert "Maria" not in result.redaction.redacted_text

    # Detections are category + count only.
    counts = result.redaction.category_counts()
    assert counts["NAME"] == 2
    assert counts["EMAIL"] == 1

    # Story: newsletter produced, draft status, provenance wired.
    assert result.story.variants.newsletter
    assert result.story.status == StoryStatus.DRAFT
    assert result.story.provenance.source_hash == testimonial.source_hash
    assert "redact@1.0" in result.story.provenance.prompt_version
    assert "generate@1.0" in result.story.provenance.prompt_version

    # Both model tasks were invoked with the pinned models.
    assert settings.redaction_model in fake.calls
    assert settings.generation_model in fake.calls
