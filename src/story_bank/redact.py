"""PII redaction — model pass (PRD §8.1).

M0 implements the recall-biased model pass that returns typed placeholders and a
category-only detection list. The deterministic regex/dictionary backstop is added
in M1 (Phase 2); ``backstop_version`` is left empty until then.
"""

from __future__ import annotations

from .client import ModelClient
from .config import settings
from .prompts import load_prompt, parse_json_object
from .schema import Detection, DetectionSource, PIICategory, RedactionResult, Testimonial

REDACT_PROMPT_NAME = "redact.v1"


def _coerce_detections(raw: list[dict]) -> list[Detection]:
    detections: list[Detection] = []
    for item in raw:
        try:
            category = PIICategory(str(item.get("category", "")).upper())
        except ValueError:
            category = PIICategory.OTHER
        placeholder = str(item.get("placeholder") or f"[{category.value}]")
        count = int(item.get("count", 1) or 0)
        detections.append(
            Detection(
                category=category,
                placeholder=placeholder,
                count=count,
                source=DetectionSource.MODEL,
            )
        )
    return detections


def redact(testimonial: Testimonial, client: ModelClient | None = None) -> RedactionResult:
    """Run the model redaction pass over a testimonial."""
    client = client or ModelClient()
    prompt = load_prompt(REDACT_PROMPT_NAME)

    completion = client.complete(
        prompt=prompt.render_user(source_text=testimonial.source_text),
        model=settings.redaction_model,
        system=prompt.system,
        temperature=0.0,
    )

    data = parse_json_object(completion.text)
    redacted_text = str(data.get("redacted_text", ""))
    detections = _coerce_detections(data.get("detections", []) or [])

    return RedactionResult(
        testimonial_id=testimonial.id,
        redacted_text=redacted_text,
        detections=detections,
        model_version=settings.redaction_model,
        prompt_version=prompt.version,
        backstop_version="",
    )
