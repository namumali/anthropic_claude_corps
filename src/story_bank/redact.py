"""PII redaction — model pass + deterministic backstop (PRD §8.1, §B3).

Two layers:
1. A recall-biased model pass that returns typed placeholders + a category-only
   detection list.
2. A deterministic regex/dictionary backstop that runs AFTER the model and catches
   structured PII the model may miss (emails, phones, SSN/ID, ZIP, street
   addresses, URLs/social handles). Backstop detections are marked
   ``source=backstop``.

The backstop is the safety net behind the headline metric (recall >= 0.99,
leakage = 0): even if the model misses a structured identifier, the regex layer
removes it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .client import ModelClient
from .config import settings
from .prompts import load_prompt, parse_json_object
from .schema import Detection, DetectionSource, PIICategory, RedactionResult, Testimonial

REDACT_PROMPT_NAME = "redact.v1"
BACKSTOP_VERSION = "backstop@1.0"


# --------------------------------------------------------------------------- #
# Deterministic backstop
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class BackstopRule:
    category: PIICategory
    pattern: re.Pattern[str]


_STREET_SUFFIX = (
    r"(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Boulevard|Blvd|Drive|Dr|Court|Ct|"
    r"Way|Place|Pl|Terrace|Ter|Circle|Cir|Trail|Trl|Parkway|Pkwy|Highway|Hwy)"
)
_UNIT = r"(?:,?\s*(?:Apartment|Apt|Suite|Ste|Unit|#)\.?\s*\w+)?"

# Order matters: more specific / structured patterns run first so they win the
# span before looser patterns (e.g. emails before generic handles, addresses
# before bare ZIPs).
_RULES: list[BackstopRule] = [
    # Emails
    BackstopRule(
        PIICategory.EMAIL,
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
    # URLs and social handles
    BackstopRule(
        PIICategory.URL_HANDLE,
        re.compile(r"\b(?:https?://|www\.)[^\s,)\]]+", re.IGNORECASE),
    ),
    BackstopRule(
        PIICategory.URL_HANDLE,
        re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]{2,}"),
    ),
    # US Social Security numbers
    BackstopRule(PIICategory.ID, re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    # Case / record IDs: LETTERS-DIGITS... (e.g. HH-2026-00417, ID# A12345)
    BackstopRule(
        PIICategory.ID,
        re.compile(r"\b[A-Z]{2,}-(?:[A-Z0-9]+-)*[A-Z0-9]*\d[A-Z0-9]*\b"),
    ),
    # Keyword-prefixed IDs (e.g. "case #A12345", "ID: 998877"). The trailing token
    # must contain a digit so plain words like "caseworker" / "case reference"
    # are not misread as identifiers.
    BackstopRule(
        PIICategory.ID,
        re.compile(
            r"\b(?:ID|case|record|file)\s*#?\s*[:#]?\s*(?=[A-Za-z0-9]*\d)[A-Z0-9]{4,}\b",
            re.IGNORECASE,
        ),
    ),
    # Phone numbers: (217) 555-0143, 312-555-0199, 555.867.5309, +1 555 555 5555
    BackstopRule(
        PIICategory.PHONE,
        re.compile(
            r"(?<!\w)(?:\+?1[\s.\-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.\-])\d{3}[\s.\-]\d{4}(?!\w)"
        ),
    ),
    # Street addresses: number + (street words) + suffix + optional unit
    BackstopRule(
        PIICategory.ADDRESS,
        re.compile(
            rf"\b\d{{1,6}}\s+(?:[A-Z][A-Za-z'.]+\s+){{0,4}}{_STREET_SUFFIX}\b{_UNIT}",
        ),
    ),
    # ZIP / postal codes (run after addresses so address ZIPs are already gone)
    BackstopRule(PIICategory.ID, re.compile(r"\b\d{5}(?:-\d{4})?\b")),
]

_PLACEHOLDER_RE = re.compile(r"\[[A-Z_]+\]")


def _spans_of_placeholders(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _PLACEHOLDER_RE.finditer(text)]


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < e and s < end for s, e in spans)


def apply_backstop(text: str) -> tuple[str, list[Detection]]:
    """Run the deterministic regex pass over text already containing placeholders.

    Returns the further-redacted text and the backstop detections (category +
    count only). Existing ``[PLACEHOLDER]`` spans are never matched again.
    """
    counts: dict[PIICategory, int] = {}

    for rule in _RULES:
        placeholder = f"[{rule.category.value}]"

        # Bind loop vars as defaults so the closure doesn't capture them by
        # reference (avoids the cell-var-from-loop pitfall).
        def _replace(
            match: re.Match[str],
            _category: PIICategory = rule.category,
            _placeholder: str = placeholder,
        ) -> str:
            # Skip matches that fall inside an already-inserted placeholder.
            protected = _spans_of_placeholders(match.string)
            if _overlaps(match.start(), match.end(), protected):
                return match.group(0)
            counts[_category] = counts.get(_category, 0) + 1
            return _placeholder

        text = rule.pattern.sub(_replace, text)

    detections = [
        Detection(
            category=category,
            placeholder=f"[{category.value}]",
            count=count,
            source=DetectionSource.BACKSTOP,
        )
        for category, count in counts.items()
    ]
    return text, detections


# --------------------------------------------------------------------------- #
# Model pass
# --------------------------------------------------------------------------- #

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


def _model_redact(testimonial: Testimonial, client: ModelClient) -> tuple[str, list[Detection], str]:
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
    return redacted_text, detections, prompt.version


def redact(testimonial: Testimonial, client: ModelClient | None = None) -> RedactionResult:
    """Full redaction: model pass followed by the deterministic backstop."""
    client = client or ModelClient()
    redacted_text, model_detections, prompt_version = _model_redact(testimonial, client)

    backstopped_text, backstop_detections = apply_backstop(redacted_text)

    return RedactionResult(
        testimonial_id=testimonial.id,
        redacted_text=backstopped_text,
        detections=model_detections + backstop_detections,
        model_version=settings.redaction_model,
        prompt_version=prompt_version,
        backstop_version=BACKSTOP_VERSION,
    )


def redact_terms(
    text: str, terms: list[str], category: PIICategory = PIICategory.OTHER
) -> tuple[str, list[Detection]]:
    """Manually redact user-specified terms (UI override / addition).

    Each non-empty term is replaced (case-insensitive, whole occurrences) with the
    chosen category placeholder. Returns the new text and one detection per term
    actually found.
    """
    placeholder = f"[{category.value}]"
    detections: list[Detection] = []
    for term in terms:
        term = term.strip()
        if not term:
            continue
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        new_text, n = pattern.subn(placeholder, text)
        if n:
            text = new_text
            detections.append(
                Detection(
                    category=category,
                    placeholder=placeholder,
                    count=n,
                    source=DetectionSource.BACKSTOP,
                )
            )
    return text, detections


def backstop_only(testimonial: Testimonial) -> RedactionResult:
    """Deterministic-only redaction (no model). Used for offline eval / smoke tests.

    Recall will be lower than the full pipeline because the regex layer cannot
    catch unstructured PII (names, cities, health conditions). This exists to
    exercise the eval harness without an API key, not to meet the M1 gate.
    """
    backstopped_text, backstop_detections = apply_backstop(testimonial.source_text)
    return RedactionResult(
        testimonial_id=testimonial.id,
        redacted_text=backstopped_text,
        detections=backstop_detections,
        model_version="",
        prompt_version="",
        backstop_version=BACKSTOP_VERSION,
    )
