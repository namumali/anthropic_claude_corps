"""Offline demo client (no API key) — a drop-in for ``ModelClient``.

Lets the Streamlit UI and tests exercise the full flow deterministically without
network/API access. It parses the rendered prompt, performs *real* deterministic
redaction via the backstop, and returns lightly templated, source-grounded
variants. Clearly labeled as demo output; not a substitute for the live model.
"""

from __future__ import annotations

import json
import re

from .client import Completion, Usage
from .redact import apply_backstop

_BLOCK_RE = re.compile(r"---\s*\n(.*?)\n\s*---", re.DOTALL)


def _blocks(prompt: str) -> list[str]:
    return [b.strip() for b in _BLOCK_RE.findall(prompt)]


def _count_sentences(text: str) -> int:
    return max(1, len([s for s in re.split(r"[.!?]+", text) if s.strip()]))


class DemoClient:
    """Mimics ``ModelClient.complete`` using the backstop + templates."""

    def __init__(self) -> None:
        self.cumulative_cost_usd = 0.0

    def complete(self, *, prompt, model, system=None, max_tokens=None, temperature=0.0):
        system = system or ""
        blocks = _blocks(prompt)

        if "redaction engine" in system:
            source = blocks[0] if blocks else ""
            redacted, detections = apply_backstop(source)
            payload = {
                "redacted_text": redacted,
                "detections": [
                    {"category": d.category.value, "placeholder": d.placeholder, "count": d.count}
                    for d in detections
                ],
            }
        elif "storyteller" in system:
            redacted = blocks[0] if blocks else ""
            social = (redacted[:250] + " #community").strip()
            if len(social) > 280:
                social = social[:277] + "..."
            payload = {
                "grant": f"With community support, the person in this story made real progress. {redacted}",
                "newsletter": f"Here's a story from our work. {redacted}",
                "social": social,
                "grounding_flags": [],
            }
        elif "fact-checker" in system:
            story_text = blocks[-1] if blocks else ""
            payload = {"unsupported_claims": [], "total_claims": _count_sentences(story_text)}
        elif "communications editor" in system:
            payload = {"clarity": 4, "tone": 4, "usefulness": 4, "justification": "Demo score."}
        else:
            payload = {}

        return Completion(
            text=json.dumps(payload),
            usage=Usage(model=model, input_tokens=0, output_tokens=0, cost_usd=0.0),
        )
