"""Story generation — newsletter blurb (PRD §8.2).

M0 produces a single grounded newsletter variant from the REDACTED source. The
grant and social variants, plus the faithfulness checker, arrive in M2.
"""

from __future__ import annotations

from .client import ModelClient
from .config import settings
from .prompts import load_prompt, parse_json_object
from .schema import (
    Provenance,
    RedactionResult,
    Story,
    StoryStatus,
    StoryVariants,
)

GENERATE_PROMPT_NAME = "generate.v1"


def generate_newsletter(
    redaction: RedactionResult,
    *,
    voice: str | None = None,
    reading_level: str | None = None,
    source_hash: str = "",
    client: ModelClient | None = None,
) -> Story:
    """Generate a grounded newsletter blurb from a redaction result."""
    client = client or ModelClient()
    voice = voice or settings.default_voice
    reading_level = reading_level or settings.default_reading_level
    prompt = load_prompt(GENERATE_PROMPT_NAME)

    completion = client.complete(
        prompt=prompt.render_user(
            voice=voice,
            reading_level=reading_level,
            redacted_text=redaction.redacted_text,
        ),
        model=settings.generation_model,
        system=prompt.system,
        temperature=0.3,
    )

    data = parse_json_object(completion.text)
    newsletter = str(data.get("newsletter", "")).strip()
    grounding_flags = [str(f) for f in (data.get("grounding_flags") or [])]

    combined_prompt_version = f"{redaction.prompt_version} / {prompt.version}"
    return Story(
        testimonial_id=redaction.testimonial_id,
        variants=StoryVariants(newsletter=newsletter),
        voice=voice,
        reading_level=reading_level,
        grounding_flags=grounding_flags,
        status=StoryStatus.DRAFT,
        provenance=Provenance(
            source_hash=source_hash,
            model_version=settings.generation_model,
            prompt_version=combined_prompt_version,
        ),
    )
