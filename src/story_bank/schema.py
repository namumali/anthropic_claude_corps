"""Pydantic data model for Story Bank Builder (PRD §6).

Privacy invariant (PRD §12): ``Detection`` stores **category + count only** — it
never holds the raw PII value. Raw ``source_text`` is transient and excluded from
any persisted/exported artifact by default.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field, NonNegativeInt


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid4())


class IngestMethod(str, Enum):
    PASTE = "paste"
    UPLOAD = "upload"


class PIICategory(str, Enum):
    """Fixed PII taxonomy (PRD §6 / §8.1)."""

    NAME = "NAME"
    ADDRESS = "ADDRESS"
    CITY = "CITY"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    ID = "ID"
    DOB_AGE = "DOB_AGE"
    ORG_SCHOOL = "ORG_SCHOOL"
    HEALTH = "HEALTH"
    IMMIGRATION = "IMMIGRATION"
    FINANCIAL = "FINANCIAL"
    URL_HANDLE = "URL_HANDLE"
    OTHER = "OTHER"


class DetectionSource(str, Enum):
    MODEL = "model"
    BACKSTOP = "backstop"


class StoryStatus(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class Detection(BaseModel):
    """A redacted PII span — category + count only, never the raw value."""

    category: PIICategory
    placeholder: str  # e.g. "[NAME]"
    count: NonNegativeInt = 0
    source: DetectionSource = DetectionSource.MODEL


class Testimonial(BaseModel):
    """Raw input. ``source_text`` is transient and must not be persisted/logged."""

    id: str = Field(default_factory=_uuid)
    source_text: str
    source_hash: str = ""
    ingested_at: datetime = Field(default_factory=_utcnow)
    ingest_method: IngestMethod = IngestMethod.PASTE

    def model_post_init(self, __context: object) -> None:
        if not self.source_hash and self.source_text:
            object.__setattr__(self, "source_hash", self.compute_hash(self.source_text))

    @staticmethod
    def compute_hash(text: str) -> str:
        return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class RedactionResult(BaseModel):
    testimonial_id: str
    redacted_text: str  # with [CATEGORY] placeholders
    detections: list[Detection] = Field(default_factory=list)
    model_version: str = ""
    prompt_version: str = ""
    backstop_version: str = ""

    def category_counts(self) -> dict[str, int]:
        """Aggregate counts by category for the redaction report (no raw values)."""
        counts: dict[str, int] = {}
        for d in self.detections:
            counts[d.category.value] = counts.get(d.category.value, 0) + d.count
        return counts


class Consent(BaseModel):
    obtained: bool = False
    source_note: str = ""  # how/when consent was recorded
    recorded_by: str = ""
    recorded_at: datetime | None = None


class Provenance(BaseModel):
    source_hash: str = ""
    model_version: str = ""
    prompt_version: str = ""
    generated_at: datetime = Field(default_factory=_utcnow)
    reviewer: str | None = None
    reviewed_at: datetime | None = None


class StoryVariants(BaseModel):
    grant: str = ""
    newsletter: str = ""
    social: str = ""


class Story(BaseModel):
    id: str = Field(default_factory=_uuid)
    testimonial_id: str
    variants: StoryVariants = Field(default_factory=StoryVariants)
    voice: str = ""
    reading_level: str = ""
    grounding_flags: list[str] = Field(default_factory=list)  # sentences needing review
    status: StoryStatus = StoryStatus.DRAFT
    consent: Consent | None = None
    provenance: Provenance = Field(default_factory=Provenance)

    def is_publishable(self) -> bool:
        """Publishable only when approved AND consent is recorded (PRD §D1/§D2)."""
        return (
            self.status == StoryStatus.APPROVED
            and self.consent is not None
            and self.consent.obtained
        )
