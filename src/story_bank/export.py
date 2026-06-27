"""Story export + publishability guard (PRD §6.2, §E1/§E2, §D1/§D2).

Builds the illustrative export JSON from §6.2 and enforces the consent gate:
a story may only be exported as *publishable* when it is APPROVED and consent is
recorded. The export carries provenance and a category-only redaction summary —
never raw PII.
"""

from __future__ import annotations

import json

from .schema import RedactionResult, Story


class ConsentError(RuntimeError):
    """Raised when a publishable export is attempted without consent + approval."""


def redaction_summary(redaction: RedactionResult) -> dict:
    counts = redaction.category_counts()
    return {
        "categories_removed": sorted(counts.keys()),
        "counts": counts,
    }


def build_export(story: Story, redaction: RedactionResult | None = None) -> dict:
    """Assemble the §6.2 export dict. No raw PII is included."""
    consent = None
    if story.consent is not None:
        consent = {
            "obtained": story.consent.obtained,
            "source_note": story.consent.source_note,
            "recorded_by": story.consent.recorded_by,
            "recorded_at": story.consent.recorded_at.isoformat()
            if story.consent.recorded_at
            else None,
        }

    export = {
        "id": story.id,
        "status": story.status.value,
        "variants": {
            "grant": story.variants.grant,
            "newsletter": story.variants.newsletter,
            "social": story.variants.social,
        },
        "voice": story.voice,
        "reading_level": story.reading_level,
        "redaction": redaction_summary(redaction) if redaction else {},
        "consent": consent,
        "grounding_flags": story.grounding_flags,
        "provenance": {
            "source_hash": story.provenance.source_hash,
            "model_version": story.provenance.model_version,
            "prompt_version": story.provenance.prompt_version,
            "generated_at": story.provenance.generated_at.isoformat(),
            "reviewer": story.provenance.reviewer,
            "reviewed_at": story.provenance.reviewed_at.isoformat()
            if story.provenance.reviewed_at
            else None,
        },
    }
    return export


def export_json(story: Story, redaction: RedactionResult | None = None, *, indent: int = 2) -> str:
    return json.dumps(build_export(story, redaction), indent=indent)


def publishable_export_json(story: Story, redaction: RedactionResult | None = None) -> str:
    """Return the export JSON only if the story is publishable, else raise.

    Publishable == APPROVED status AND recorded consent (PRD §D1/§D2).
    """
    if not story.is_publishable():
        raise ConsentError(
            "Story is not publishable: requires APPROVED status and recorded consent."
        )
    return export_json(story, redaction)
