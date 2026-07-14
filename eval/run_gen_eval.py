"""Generation eval (PRD §9): faithfulness + story quality over the labeled set.

Usage::

    python -m eval.run_gen_eval            # full pipeline; needs API key
    python -m eval.run_gen_eval --limit 5  # quick subset

For each case: redact -> generate 3 variants -> faithfulness check -> quality
rubric. Aggregates a micro-averaged faithfulness score and a mean quality score,
checks them against the M2 thresholds, and writes a timestamped md+CSV report.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from src.story_bank.client import ModelClient
from src.story_bank.config import settings
from src.story_bank.generate import generate_story
from src.story_bank.ingest import ingest_text
from src.story_bank.quality import score_quality
from src.story_bank.redact import redact
from src.story_bank.verify import check_faithfulness


@dataclass
class CaseGenScore:
    case_id: str
    grounded_claims: int
    total_claims: int
    n_flags: int
    quality_mean: float
    n_variants: int

    @property
    def faithfulness(self) -> float:
        return self.grounded_claims / self.total_claims if self.total_claims else 1.0


@dataclass
class GenAggregate:
    cases: list[CaseGenScore] = field(default_factory=list)

    @property
    def faithfulness(self) -> float:
        total = sum(c.total_claims for c in self.cases)
        grounded = sum(c.grounded_claims for c in self.cases)
        return grounded / total if total else 1.0

    @property
    def quality(self) -> float:
        scored = [c for c in self.cases if c.n_variants]
        if not scored:
            return 0.0
        return sum(c.quality_mean for c in scored) / len(scored)

    @property
    def total_flags(self) -> int:
        return sum(c.n_flags for c in self.cases)


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(client: ModelClient | None = None, limit: int | None = None) -> tuple[GenAggregate, dict]:
    client = client or ModelClient()
    cases = load_cases(settings.eval_dataset_dir / "cases.jsonl")
    if limit:
        cases = cases[:limit]

    agg = GenAggregate()
    for case in cases:
        testimonial = ingest_text(case["text"])
        redaction = redact(testimonial, client=client)
        story = generate_story(redaction, source_hash=testimonial.source_hash, client=client)
        faith = check_faithfulness(redaction.redacted_text, story, client=client)
        qual = score_quality(story, client=client)
        agg.cases.append(
            CaseGenScore(
                case_id=case["id"],
                grounded_claims=sum(cv.grounded_claims for cv in faith.per_channel),
                total_claims=faith.total_claims,
                n_flags=len(faith.flags),
                quality_mean=qual.mean,
                n_variants=len(qual.per_channel),
            )
        )

    meta = {
        "n_cases": len(cases),
        "generation_prompt": "generate.v2",
        "verify_prompt": "verify.v1",
        "quality_prompt": "quality.v1",
        "model": settings.generation_model,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    return agg, meta


def _verdict(agg: GenAggregate) -> bool:
    t = settings.thresholds
    return agg.faithfulness >= t.faithfulness_min and agg.quality >= t.quality_min


def write_reports(agg: GenAggregate, meta: dict) -> tuple[Path, Path]:
    reports_dir = Path(settings.eval_reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = meta["generated_at"].replace(":", "").replace("-", "")
    base = reports_dir / f"generation_{stamp}"
    md_path, csv_path = base.with_suffix(".md"), base.with_suffix(".csv")
    t = settings.thresholds
    passed = _verdict(agg)

    md = [
        "# Generation Eval Report (faithfulness + quality)",
        "",
        f"- **Generated:** {meta['generated_at']}",
        f"- **Cases:** {meta['n_cases']}",
        f"- **Model:** {meta['model']}",
        f"- **Prompts:** {meta['generation_prompt']} / {meta['verify_prompt']} / {meta['quality_prompt']}",
        "",
        "## Headline metrics",
        "",
        "| Metric | Value | Threshold | Pass |",
        "|---|---|---|---|",
        f"| Faithfulness | {agg.faithfulness:.4f} | >= {t.faithfulness_min} | "
        f"{'YES' if agg.faithfulness >= t.faithfulness_min else 'NO'} |",
        f"| Story quality | {agg.quality:.2f} | >= {t.quality_min} | "
        f"{'YES' if agg.quality >= t.quality_min else 'NO'} |",
        f"| Ungrounded claims flagged | {agg.total_flags} | (review) | - |",
        "",
        f"## Verdict: {'PASS' if passed else 'FAIL'}",
        "",
        "## Per-case",
        "",
        "| Case | Faithfulness | Flags | Quality |",
        "|---|---|---|---|",
    ]
    for c in agg.cases:
        md.append(f"| {c.case_id} | {c.faithfulness:.3f} | {c.n_flags} | {c.quality_mean:.2f} |")
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "faithfulness", "grounded_claims", "total_claims", "flags", "quality_mean"])
        for c in agg.cases:
            w.writerow([c.case_id, f"{c.faithfulness:.4f}", c.grounded_claims,
                        c.total_claims, c.n_flags, f"{c.quality_mean:.2f}"])
        w.writerow([])
        w.writerow(["AGGREGATE", f"{agg.faithfulness:.4f}", "", "", agg.total_flags, f"{agg.quality:.2f}"])

    return md_path, csv_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the generation (faithfulness + quality) eval.")
    parser.add_argument("--limit", type=int, default=None, help="Only run the first N cases.")
    parser.add_argument("--no-report", action="store_true", help="Skip writing report files.")
    args = parser.parse_args(argv)

    try:
        settings.require_api_key()
    except RuntimeError as exc:
        print(f"Config error: {exc}")
        return 3

    agg, meta = run(limit=args.limit)
    t = settings.thresholds
    passed = _verdict(agg)
    print(f"Cases: {meta['n_cases']}")
    print(f"Faithfulness: {agg.faithfulness:.4f}  (threshold >= {t.faithfulness_min})")
    print(f"Story quality: {agg.quality:.2f}  (threshold >= {t.quality_min})")
    print(f"Flags: {agg.total_flags}")
    print(f"Verdict: {'PASS' if passed else 'FAIL'}")

    if not args.no_report:
        md_path, csv_path = write_reports(agg, meta)
        print(f"Report: {md_path}")
        print(f"CSV:    {csv_path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
