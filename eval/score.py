"""Redaction scorer (PRD §9.2/§9.3).

Compares redacted output against gold PII labels and computes the headline
metrics that gate a release:

- **recall**   = redacted gold spans / total gold spans
- **leakage**  = count of gold PII spans whose raw text still appears in the output
- **precision** = redacted gold spans / total placeholders inserted

Methodology (deliberately simple and auditable):
- A gold span is considered *leaked* if its raw text still appears in the
  redacted output (case-insensitive, whitespace-normalized, with word boundaries
  for alphanumeric spans so e.g. age "9" doesn't match inside other numbers).
- A gold span is considered *redacted* if it is not leaked.
- "Placeholders inserted" counts ``[CATEGORY]`` tokens in the output; precision
  therefore penalizes over-redaction (the recall-biased prompt trades some
  precision for safety, hence the lower 0.90 threshold).

The scorer never persists raw PII — it only reads gold labels at eval time to
produce aggregate counts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PLACEHOLDER_RE = re.compile(r"\[[A-Z_]+\]")


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def is_leaked(span: str, redacted_norm: str) -> bool:
    """True if the gold span text still appears in the normalized redacted output."""
    needle = _normalize(span)
    if not needle:
        return False
    prefix = r"\b" if needle[0].isalnum() else ""
    suffix = r"\b" if needle[-1].isalnum() else ""
    pattern = re.compile(prefix + re.escape(needle) + suffix)
    return pattern.search(redacted_norm) is not None


@dataclass
class CaseScore:
    case_id: str
    total_gold: int
    redacted_gold: int
    leaked: int
    placeholders: int
    leaked_categories: list[str] = field(default_factory=list)

    @property
    def recall(self) -> float:
        return self.redacted_gold / self.total_gold if self.total_gold else 1.0

    @property
    def precision(self) -> float:
        return self.redacted_gold / self.placeholders if self.placeholders else 1.0


def score_case(case_id: str, redacted_text: str, gold_labels: list[dict]) -> CaseScore:
    redacted_norm = _normalize(redacted_text)
    leaked = 0
    leaked_categories: list[str] = []
    for label in gold_labels:
        if is_leaked(label["text"], redacted_norm):
            leaked += 1
            leaked_categories.append(label.get("category", "OTHER"))
    total = len(gold_labels)
    placeholders = len(PLACEHOLDER_RE.findall(redacted_text))
    return CaseScore(
        case_id=case_id,
        total_gold=total,
        redacted_gold=total - leaked,
        leaked=leaked,
        placeholders=placeholders,
        leaked_categories=leaked_categories,
    )


@dataclass
class AggregateScore:
    cases: list[CaseScore]

    @property
    def total_gold(self) -> int:
        return sum(c.total_gold for c in self.cases)

    @property
    def total_redacted_gold(self) -> int:
        return sum(c.redacted_gold for c in self.cases)

    @property
    def total_placeholders(self) -> int:
        return sum(c.placeholders for c in self.cases)

    @property
    def leakage(self) -> int:
        return sum(c.leaked for c in self.cases)

    @property
    def recall(self) -> float:
        return self.total_redacted_gold / self.total_gold if self.total_gold else 1.0

    @property
    def precision(self) -> float:
        return (
            self.total_redacted_gold / self.total_placeholders
            if self.total_placeholders
            else 1.0
        )

    def passes(self, *, recall_min: float, precision_min: float, leakage_max: int) -> bool:
        return (
            self.recall >= recall_min
            and self.precision >= precision_min
            and self.leakage <= leakage_max
        )


def aggregate(case_scores: list[CaseScore]) -> AggregateScore:
    return AggregateScore(cases=case_scores)
