"""Story generation — grant / newsletter / social variants (PRD §8.2, M2).

Produces three grounded variants from the REDACTED source in a single call, with
voice-preset and reading-level controls wired through config and the prompt.
"""

from __future__ import annotations

from .client import ModelClient
from .config import VOICE_PRESETS, settings
from .prompts import load_prompt, parse_json_object
from .schema import (
    Provenance,
    RedactionResult,
    Story,
    StoryStatus,
    StoryVariants,
)

GENERATE_PROMPT_NAME = "generate.v2"
SOCIAL_MAX_CHARS = 280


def resolve_voice(voice: str | None) -> tuple[str, str]:
    """Return (label, description). A known preset expands to its description;
    a free-form voice is used as both label and description."""
    label = voice or settings.default_voice
    description = VOICE_PRESETS.get(label, label)
    return label, description


def generate_story(
    redaction: RedactionResult,
    *,
    voice: str | None = None,
    reading_level: str | None = None,
    source_hash: str = "",
    client: ModelClient | None = None,
) -> Story:
    """Generate grant, newsletter, and social variants from a redaction result."""
    client = client or ModelClient()
    voice_label, voice_description = resolve_voice(voice)
    reading_level = reading_level or settings.default_reading_level
    prompt = load_prompt(GENERATE_PROMPT_NAME)

    completion = client.complete(
        prompt=prompt.render_user(
            voice=voice_description,
            reading_level=reading_level,
            redacted_text=redaction.redacted_text,
        ),
        model=settings.generation_model,
        system=prompt.system,
        temperature=0.3,
    )

    data = parse_json_object(completion.text)
    variants = StoryVariants(
        grant=str(data.get("grant", "")).strip(),
        newsletter=str(data.get("newsletter", "")).strip(),
        social=str(data.get("social", "")).strip(),
    )
    grounding_flags = [str(f) for f in (data.get("grounding_flags") or [])]

    combined_prompt_version = f"{redaction.prompt_version} / {prompt.version}"
    return Story(
        testimonial_id=redaction.testimonial_id,
        variants=variants,
        voice=voice_label,
        reading_level=reading_level,
        grounding_flags=grounding_flags,
        status=StoryStatus.DRAFT,
        provenance=Provenance(
            source_hash=source_hash,
            model_version=settings.generation_model,
            prompt_version=combined_prompt_version,
        ),
    )
