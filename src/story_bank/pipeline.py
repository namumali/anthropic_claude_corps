"""End-to-end pipeline + CLI: ingest -> redact -> generate -> verify (PRD §7.1).

Usage::

    python -m src.story_bank.pipeline eval/dataset/sample1.txt
    python -m src.story_bank.pipeline --text "Raw testimonial..." --voice formal
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass

from .client import ModelClient
from .config import settings
from .generate import generate_story
from .ingest import ingest_file, ingest_text
from .redact import redact
from .schema import RedactionResult, Story, Testimonial
from .verify import FaithfulnessResult, apply_grounding_flags, check_faithfulness

logger = logging.getLogger("story_bank.pipeline")


@dataclass
class PipelineResult:
    testimonial: Testimonial
    redaction: RedactionResult
    story: Story
    faithfulness: FaithfulnessResult
    elapsed_s: float = 0.0
    cost_usd: float = 0.0


def run_pipeline(
    testimonial: Testimonial,
    *,
    voice: str | None = None,
    reading_level: str | None = None,
    client: ModelClient | None = None,
) -> PipelineResult:
    """Run redact -> generate (3 variants) -> faithfulness check for one testimonial.

    Records per-story latency and cost (PRD §5/§11) and warns if the cost exceeds
    the configured budget.
    """
    client = client or ModelClient()
    cost_before = getattr(client, "cumulative_cost_usd", 0.0)
    start = time.perf_counter()

    redaction = redact(testimonial, client=client)
    story = generate_story(
        redaction,
        voice=voice,
        reading_level=reading_level,
        source_hash=testimonial.source_hash,
        client=client,
    )
    faithfulness = check_faithfulness(redaction.redacted_text, story, client=client)
    apply_grounding_flags(story, faithfulness)

    elapsed_s = time.perf_counter() - start
    cost_usd = getattr(client, "cumulative_cost_usd", 0.0) - cost_before
    logger.info("pipeline_complete elapsed_s=%.2f cost_usd=%.6f", elapsed_s, cost_usd)
    if cost_usd > settings.thresholds.cost_per_story_usd_max:
        logger.warning(
            "cost_per_story_exceeded cost_usd=%.6f budget_usd=%.6f",
            cost_usd, settings.thresholds.cost_per_story_usd_max,
        )
    if elapsed_s > settings.thresholds.latency_p95_s_max:
        logger.warning(
            "latency_exceeded elapsed_s=%.2f budget_s=%.2f",
            elapsed_s, settings.thresholds.latency_p95_s_max,
        )

    return PipelineResult(
        testimonial=testimonial,
        redaction=redaction,
        story=story,
        faithfulness=faithfulness,
        elapsed_s=elapsed_s,
        cost_usd=cost_usd,
    )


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

    variants = result.story.variants
    for channel, text in (
        ("GRANT PARAGRAPH", variants.grant),
        ("NEWSLETTER BLURB", variants.newsletter),
        (f"SOCIAL CAPTION ({len(variants.social)} chars)", variants.social),
    ):
        print("\n" + rule)
        print(f"{channel}  (voice={result.story.voice}, "
              f"reading_level={result.story.reading_level})")
        print(rule)
        print(text or "(empty)")

    print("\n" + rule)
    print(f"FAITHFULNESS: {result.faithfulness.score:.3f} "
          f"({result.faithfulness.total_unsupported} unsupported / "
          f"{result.faithfulness.total_claims} claims)")
    print(rule)
    if result.story.grounding_flags:
        for flag in result.story.grounding_flags:
            print(f"  - {flag}")
    else:
        print("  (all claims grounded)")

    print("\n" + rule)
    print(f"status={result.story.status.value}  "
          f"source_hash={result.testimonial.source_hash}  "
          f"prompt_version={result.story.provenance.prompt_version}")
    print(f"latency={result.elapsed_s:.2f}s  cost=${result.cost_usd:.6f}")
    print(rule)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="StoryVault pipeline (ingest -> redact -> 3 variants -> verify)."
    )
    parser.add_argument("path", nargs="?", help="Path to a .txt/.md testimonial.")
    parser.add_argument("--text", help="Raw testimonial text (instead of a file path).")
    parser.add_argument("--voice", default=None, help="Voice preset or free-form voice.")
    parser.add_argument("--reading-level", default=None, help="Target reading level.")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run offline with the deterministic DemoClient (no API key needed).",
    )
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

    client: ModelClient | None = None
    if args.demo:
        from .demo import DemoClient

        client = DemoClient()
        print("Running in DEMO mode (offline, deterministic — not model output).\n",
              file=sys.stderr)
    else:
        try:
            settings.require_api_key()
        except RuntimeError as exc:
            print(f"Config error: {exc}", file=sys.stderr)
            print("Tip: pass --demo to run offline without an API key.", file=sys.stderr)
            return 3

    result = run_pipeline(
        testimonial, voice=args.voice, reading_level=args.reading_level, client=client
    )
    _print_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
