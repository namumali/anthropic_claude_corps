"""Versioned prompt loading + tolerant JSON parsing of model output.

Prompts live in ``prompts/*.vN.yaml`` (PRD §7.3) and carry a ``version`` string
that is recorded in provenance. This keeps prompt changes auditable across evals.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from .config import settings


@dataclass(frozen=True)
class Prompt:
    version: str
    system: str
    user_template: str

    def render_user(self, **kwargs: str) -> str:
        return self.user_template.format(**kwargs)


@lru_cache(maxsize=None)
def load_prompt(name: str) -> Prompt:
    """Load a prompt YAML by file stem, e.g. ``"redact.v1"``."""
    path = Path(settings.prompts_dir) / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Prompt(
        version=str(data["version"]),
        system=str(data["system"]),
        user_template=str(data["user_template"]),
    )


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def parse_json_object(text: str) -> dict:
    """Parse a JSON object from model text, tolerating code fences / surrounding prose.

    Models are instructed to return JSON only, but we defensively strip markdown
    fences and, if needed, extract the outermost ``{...}`` block.
    """
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise
