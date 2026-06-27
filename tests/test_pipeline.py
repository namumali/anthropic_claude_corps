"""Offline end-to-end pipeline test using a fake model client (no API key).

Proves the wiring: ingest -> redact -> generate (3 variants) -> faithfulness,
with detections reported as category + count only and grounded variants produced.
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
    """Returns canned JSON based on the system prompt (task), not the model.

    Redaction and faithfulness share a model in config, so we branch on system.
    """

    def __init__(self) -> None:
        self.calls: list[str] = []

    def complete(self, *, prompt, model, system=None, max_tokens=None, temperature=0.0):
        self.calls.append(model)
        system = system or ""
        if "redaction engine" in system:
            payload = {
                "redacted_text": REDACTED,
                "detections": [
                    {"category": "NAME", "placeholder": "[NAME]", "count": 2},
                    {"category": "ORG_SCHOOL", "placeholder": "[ORG_SCHOOL]", "count": 1},
                    {"category": "EMAIL", "placeholder": "[EMAIL]", "count": 1},
                ],
            }
        elif "storyteller" in system:
            payload = {
                "grant": "The organization helped a neighbor regain stability after a job loss.",
                "newsletter": "After losing her job, a neighbor turned to the food bank and found her footing again.",
                "social": "From crisis to comeback. Your support feeds hope. #community",
                "grounding_flags": [],
            }
        elif "fact-checker" in system:
            payload = {"unsupported_claims": [], "total_claims": 3}
        else:
            payload = {"clarity": 5, "tone": 5, "usefulness": 4, "justification": "ok"}
        return Completion(
            text=json.dumps(payload),
            usage=Usage(model=model, input_tokens=10, output_tokens=20, cost_usd=0.0),
        )


def test_pipeline_end_to_end_offline():
    testimonial = ingest_file(settings.eval_dataset_dir / "sample1.txt")
    fake = FakeClient()

    result = run_pipeline(testimonial, voice="warm", reading_level="grade 8", client=fake)

    # Redaction: placeholders present, no obvious raw PII leaked.
    assert "[NAME]" in result.redaction.redacted_text
    assert "Maria" not in result.redaction.redacted_text
    counts = result.redaction.category_counts()
    assert counts["NAME"] == 2

    # All three variants produced.
    assert result.story.variants.grant
    assert result.story.variants.newsletter
    assert result.story.variants.social
    assert len(result.story.variants.social) <= 280

    # Provenance + status.
    assert result.story.status == StoryStatus.DRAFT
    assert result.story.provenance.source_hash == testimonial.source_hash
    assert "redact@1.0" in result.story.provenance.prompt_version
    assert "generate@2.0" in result.story.provenance.prompt_version

    # Faithfulness: nothing unsupported -> score 1.0, no flags.
    assert result.faithfulness.score == 1.0
    assert result.story.grounding_flags == []

    assert settings.redaction_model in fake.calls
    assert settings.generation_model in fake.calls
