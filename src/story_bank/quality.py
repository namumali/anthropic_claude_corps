"""Story quality rubric (PRD §9.2) via an LLM judge.

Scores each non-empty variant 1-5 on clarity, tone, and usefulness, and exposes a
single aggregate quality score (mean across dimensions and channels).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .client import ModelClient
from .config import settings
from .prompts import load_prompt, parse_json_object
from .schema import Story

QUALITY_PROMPT_NAME = "quality.v1"

CHANNELS = ("grant", "newsletter", "social")
DIMENSIONS = ("clarity", "tone", "usefulness")


def _clamp_score(value: object) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(1.0, min(5.0, score))


@dataclass
class ChannelQuality:
    channel: str
    clarity: float
    tone: float
    usefulness: float
    justification: str = ""

    @property
    def mean(self) -> float:
        return (self.clarity + self.tone + self.usefulness) / 3.0


@dataclass
class QualityResult:
    per_channel: list[ChannelQuality] = field(default_factory=list)

    @property
    def mean(self) -> float:
        if not self.per_channel:
            return 0.0
        return sum(cq.mean for cq in self.per_channel) / len(self.per_channel)


def score_quality(story: Story, *, client: ModelClient | None = None) -> QualityResult:
    client = client or ModelClient()
    prompt = load_prompt(QUALITY_PROMPT_NAME)
    result = QualityResult()

    for channel in CHANNELS:
        text = getattr(story.variants, channel, "") or ""
        if not text:
            continue
        completion = client.complete(
            prompt=prompt.render_user(channel=channel, story_text=text),
            model=settings.generation_model,
            system=prompt.system,
            temperature=0.0,
        )
        data = parse_json_object(completion.text)
        result.per_channel.append(
            ChannelQuality(
                channel=channel,
                clarity=_clamp_score(data.get("clarity")),
                tone=_clamp_score(data.get("tone")),
                usefulness=_clamp_score(data.get("usefulness")),
                justification=str(data.get("justification", "")),
            )
        )
    return result
