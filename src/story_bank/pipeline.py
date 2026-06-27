"""End-to-end M0 pipeline + CLI: ingest -> redact -> generate (PRD §7.1).

Usage::

    python -m src.story_bank.pipeline eval/dataset/sample1.txt
    python -m src.story_bank.pipeline --text "Raw testimonial..." --voice formal
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass

from .client import ModelClient
from .config import settings
from .generate import generate_newsletter
from .ingest import ingest_file, ingest_text
from .redact import redact
from .schema import RedactionResult, Story, Testimonial


@dataclass
class PipelineResult:
    testimonial: Testimonial
    redaction: RedactionResult
    story: Story


def run_pipeline(
    testimonial: Testimonial,
    *,
    voice: str | None = None,
    reading_level: str | None = None,
    client: ModelClient | None = None,
) -> PipelineResult:
    """Run ingest (already done) -> redact -> generate for one testimonial."""
    client = client or ModelClient()
    redaction = redact(testimonial, client=client)
    story = generate_newsletter(
        redaction,
        voice=voice,
        reading_level=reading_level,
        source_hash=testimonial.source_hash,
        client=client,
    )
    return PipelineResult(testimonial=testimonial, redaction=redaction, story=story)


def _print_report(result: PipelineResult) -> None:
    rule = "=" * 64
    print(rule)
    print("REDACTED TEXT")
    print(rule)
    print(result.redaction.redacted_text)

    print("\n" + rule)
    print("DETECTIONS (category + count only — no raw PII)")
    print(rule)
    counts = result.redaction.category_counts()
    if counts:
        for category, count in sorted(counts.items()):
            print(f"  {category:<12} {count}")
    else:
        print("  (none reported)")

    print("\n" + rule)
    print(f"NEWSLETTER STORY  (voice={result.story.voice}, "
          f"reading_level={result.story.reading_level})")
    print(rule)
    print(result.story.variants.newsletter)

    if result.story.grounding_flags:
        print("\n" + rule)
        print("GROUNDING FLAGS (review before publishing)")
        print(rule)
        for flag in result.story.grounding_flags:
            print(f"  - {flag}")

    print("\n" + rule)
    print(f"status={result.story.status.value}  "
          f"source_hash={result.testimonial.source_hash}  "
          f"prompt_version={result.story.provenance.prompt_version}")
    print(rule)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Story Bank Builder — M0 pipeline (ingest -> redact -> newsletter)."
    )
    parser.add_argument("path", nargs="?", help="Path to a .txt/.md testimonial.")
    parser.add_argument("--text", help="Raw testimonial text (instead of a file path).")
    parser.add_argument("--voice", default=None, help="Voice preset or free-form voice.")
    parser.add_argument("--reading-level", default=None, help="Target reading level.")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    if not args.path and not args.text:
        parser.error("Provide a file PATH or --text.")

    try:
        testimonial = (
            ingest_text(args.text) if args.text else ingest_file(args.path)
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ingest error: {exc}", file=sys.stderr)
        return 2

    try:
        settings.require_api_key()
    except RuntimeError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 3

    result = run_pipeline(
        testimonial, voice=args.voice, reading_level=args.reading_level
    )
    _print_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
