"""Faithfulness / grounding checker (PRD §8.3, §9.2).

For each generated variant, asks a verification model to list claims unsupported
by the REDACTED source. Populates ``grounding_flags`` and computes a faithfulness
score = grounded claims / total claims (aggregated across variants).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .client import ModelClient
from .config import settings
from .prompts import load_prompt, parse_json_object
from .schema import Story

VERIFY_PROMPT_NAME = "verify.v1"

CHANNELS = ("grant", "newsletter", "social")


@dataclass
class ChannelVerification:
    channel: str
    unsupported_claims: list[str] = field(default_factory=list)
    total_claims: int = 0

    @property
    def grounded_claims(self) -> int:
        return max(0, self.total_claims - len(self.unsupported_claims))


@dataclass
class FaithfulnessResult:
    per_channel: list[ChannelVerification] = field(default_factory=list)

    @property
    def flags(self) -> list[str]:
        out: list[str] = []
        for cv in self.per_channel:
            out.extend(f"[{cv.channel}] {claim}" for claim in cv.unsupported_claims)
        return out

    @property
    def total_claims(self) -> int:
        return sum(cv.total_claims for cv in self.per_channel)

    @property
    def total_unsupported(self) -> int:
        return sum(len(cv.unsupported_claims) for cv in self.per_channel)

    @property
    def score(self) -> float:
        total = self.total_claims
        if total == 0:
            return 1.0
        grounded = sum(cv.grounded_claims for cv in self.per_channel)
        return grounded / total


def _variant_text(story: Story, channel: str) -> str:
    return getattr(story.variants, channel, "") or ""


def check_faithfulness(
    redacted_text: str,
    story: Story,
    *,
    client: ModelClient | None = None,
) -> FaithfulnessResult:
    """Verify each non-empty variant against the redacted source."""
    client = client or ModelClient()
    prompt = load_prompt(VERIFY_PROMPT_NAME)
    result = FaithfulnessResult()

    for channel in CHANNELS:
        text = _variant_text(story, channel)
        if not text:
            continue
        completion = client.complete(
            prompt=prompt.render_user(
                redacted_text=redacted_text, channel=channel, story_text=text
            ),
            model=settings.faithfulness_model,
            system=prompt.system,
            temperature=0.0,
        )
        data = parse_json_object(completion.text)
        claims = [str(c) for c in (data.get("unsupported_claims") or [])]
        total = int(data.get("total_claims", 0) or 0)
        # Guard: total must be at least the number of unsupported claims found.
        total = max(total, len(claims))
        result.per_channel.append(
            ChannelVerification(channel=channel, unsupported_claims=claims, total_claims=total)
        )

    return result


def apply_grounding_flags(story: Story, result: FaithfulnessResult) -> Story:
    """Write the faithfulness flags onto the story (in place) and return it."""
    story.grounding_flags = result.flags
    return story
