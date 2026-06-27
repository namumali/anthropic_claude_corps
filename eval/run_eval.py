"""Eval runner (PRD §9): redact every labeled case, score, and write a report.

Usage::

    python -m eval.run_eval                 # full pipeline (model + backstop); needs API key
    python -m eval.run_eval --mode backstop # deterministic-only; runs offline
    python -m eval.run_eval --limit 5       # quick subset

Outputs a timestamped Markdown + CSV report to ``eval/reports/`` recording the
prompt / backstop / model versions (regression history), and prints the headline
metrics with a pass/fail verdict against the M1 thresholds.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

from src.story_bank.config import settings
from src.story_bank.ingest import ingest_text
from src.story_bank.redact import BACKSTOP_VERSION, REDACT_PROMPT_NAME, backstop_only, redact
from src.story_bank.schema import RedactionResult, Testimonial

from .score import AggregateScore, CaseScore, aggregate, score_case


def load_cases(path: Path) -> list[dict]:
    cases: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            cases.append(json.loads(line))
    return cases


def _redact_case(text: str, mode: str) -> RedactionResult:
    testimonial: Testimonial = ingest_text(text)
    if mode == "backstop":
        return backstop_only(testimonial)
    return redact(testimonial)


def run(mode: str = "full", limit: int | None = None) -> tuple[AggregateScore, dict]:
    dataset = settings.eval_dataset_dir / "cases.jsonl"
    cases = load_cases(dataset)
    if limit:
        cases = cases[:limit]

    case_scores: list[CaseScore] = []
    prompt_version = "" if mode == "backstop" else f"{REDACT_PROMPT_NAME}"
    model_version = "" if mode == "backstop" else settings.redaction_model

    for case in cases:
        result = _redact_case(case["text"], mode)
        case_scores.append(score_case(case["id"], result.redacted_text, case["labels"]))

    meta = {
        "mode": mode,
        "n_cases": len(cases),
        "n_adversarial": sum(1 for c in cases if c.get("adversarial")),
        "prompt_version": prompt_version,
        "backstop_version": BACKSTOP_VERSION,
        "model_version": model_version,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    return aggregate(case_scores), meta


def _verdict(agg: AggregateScore) -> bool:
    t = settings.thresholds
    return agg.passes(
        recall_min=t.pii_recall_min,
        precision_min=t.pii_precision_min,
        leakage_max=t.leakage_max,
    )


def write_reports(agg: AggregateScore, meta: dict) -> tuple[Path, Path]:
    reports_dir = Path(settings.eval_reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = meta["generated_at"].replace(":", "").replace("-", "")
    base = reports_dir / f"redaction_{meta['mode']}_{stamp}"
    md_path = base.with_suffix(".md")
    csv_path = base.with_suffix(".csv")
    t = settings.thresholds
    passed = _verdict(agg)

    md = [
        "# Redaction Eval Report",
        "",
        f"- **Generated:** {meta['generated_at']}",
        f"- **Mode:** {meta['mode']}",
        f"- **Cases:** {meta['n_cases']} ({meta['n_adversarial']} adversarial)",
        f"- **Model:** {meta['model_version'] or 'n/a (backstop-only)'}",
        f"- **Prompt:** {meta['prompt_version'] or 'n/a'}",
        f"- **Backstop:** {meta['backstop_version']}",
        "",
        "## Headline metrics",
        "",
        "| Metric | Value | Threshold | Pass |",
        "|---|---|---|---|",
        f"| PII recall | {agg.recall:.4f} | >= {t.pii_recall_min} | "
        f"{'YES' if agg.recall >= t.pii_recall_min else 'NO'} |",
        f"| PII precision | {agg.precision:.4f} | >= {t.pii_precision_min} | "
        f"{'YES' if agg.precision >= t.pii_precision_min else 'NO'} |",
        f"| Leakage count | {agg.leakage} | <= {t.leakage_max} | "
        f"{'YES' if agg.leakage <= t.leakage_max else 'NO'} |",
        "",
        f"**Gold spans:** {agg.total_gold} | **Redacted:** {agg.total_redacted_gold} "
        f"| **Placeholders:** {agg.total_placeholders}",
        "",
        f"## Verdict: {'PASS' if passed else 'FAIL'}",
        "",
        "## Per-case",
        "",
        "| Case | Gold | Redacted | Leaked | Recall | Leaked categories |",
        "|---|---|---|---|---|---|",
    ]
    for c in agg.cases:
        cats = ", ".join(sorted(set(c.leaked_categories))) or "-"
        md.append(
            f"| {c.case_id} | {c.total_gold} | {c.redacted_gold} | {c.leaked} | "
            f"{c.recall:.3f} | {cats} |"
        )
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["case_id", "total_gold", "redacted_gold", "leaked", "placeholders", "recall", "precision"])
        for c in agg.cases:
            writer.writerow([
                c.case_id, c.total_gold, c.redacted_gold, c.leaked,
                c.placeholders, f"{c.recall:.4f}", f"{c.precision:.4f}",
            ])
        writer.writerow([])
        writer.writerow(["AGGREGATE", agg.total_gold, agg.total_redacted_gold, agg.leakage,
                         agg.total_placeholders, f"{agg.recall:.4f}", f"{agg.precision:.4f}"])

    return md_path, csv_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the redaction eval.")
    parser.add_argument("--mode", choices=["full", "backstop"], default="full",
                        help="full = model + backstop (needs API key); backstop = deterministic only.")
    parser.add_argument("--limit", type=int, default=None, help="Only score the first N cases.")
    parser.add_argument("--no-report", action="store_true", help="Skip writing report files.")
    args = parser.parse_args(argv)

    if args.mode == "full":
        try:
            settings.require_api_key()
        except RuntimeError as exc:
            print(f"Config error: {exc}")
            print("Tip: run with --mode backstop to exercise the harness offline.")
            return 3

    agg, meta = run(mode=args.mode, limit=args.limit)
    t = settings.thresholds
    passed = _verdict(agg)

    print(f"Mode: {meta['mode']}  Cases: {meta['n_cases']} ({meta['n_adversarial']} adversarial)")
    print(f"PII recall:    {agg.recall:.4f}  (threshold >= {t.pii_recall_min})")
    print(f"PII precision: {agg.precision:.4f}  (threshold >= {t.pii_precision_min})")
    print(f"Leakage count: {agg.leakage}  (threshold <= {t.leakage_max})")
    print(f"Verdict: {'PASS' if passed else 'FAIL'}")

    if not args.no_report:
        md_path, csv_path = write_reports(agg, meta)
        print(f"Report: {md_path}")
        print(f"CSV:    {csv_path}")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
