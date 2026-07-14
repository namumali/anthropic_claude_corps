"""Pilot metrics — PII-free operational telemetry (PRD §11, Execution Plan M4).

Records lightweight events to a JSONL log so a supervised pilot can capture the
resume metric automatically: time-per-story (before/after), stories produced,
staff satisfaction, and PII incidents. Events contain only event type, an opaque
story id (uuid), a timestamp, and numeric fields — never raw text or PII.

CLI::

    python -m src.story_bank.metrics --baseline 30
    python -m src.story_bank.metrics --baseline 30 --out docs/pilot/metrics_summary.md
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .config import settings

# Event names
STORY_STARTED = "story_started"
STORY_APPROVED = "story_approved"
STORY_EXPORTED = "story_exported"
STORY_REJECTED = "story_rejected"
PII_INCIDENT = "pii_incident"
SATISFACTION = "satisfaction"


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_event(event: str, story_id: str, *, path: Path | None = None, **fields) -> dict:
    """Append a single PII-free event to the metrics log and return it."""
    path = Path(path or settings.metrics_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"event": event, "story_id": story_id, "ts": _utcnow_iso(), **fields}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    return record


def load_events(path: Path | None = None) -> list[dict]:
    path = Path(path or settings.metrics_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


@dataclass
class PilotSummary:
    stories_started: int = 0
    stories_approved: int = 0
    stories_exported: int = 0
    stories_rejected: int = 0
    pii_incidents: int = 0
    durations_min: list[float] = field(default_factory=list)
    satisfaction_scores: list[float] = field(default_factory=list)
    baseline_minutes: float | None = None

    @property
    def avg_minutes(self) -> float | None:
        return round(statistics.mean(self.durations_min), 2) if self.durations_min else None

    @property
    def median_minutes(self) -> float | None:
        return round(statistics.median(self.durations_min), 2) if self.durations_min else None

    @property
    def satisfaction_avg(self) -> float | None:
        return (
            round(statistics.mean(self.satisfaction_scores), 2)
            if self.satisfaction_scores
            else None
        )

    @property
    def time_saved_per_story(self) -> float | None:
        if self.baseline_minutes is None or self.avg_minutes is None:
            return None
        return round(self.baseline_minutes - self.avg_minutes, 2)

    @property
    def pct_faster(self) -> int | None:
        if not self.baseline_minutes or self.avg_minutes is None:
            return None
        return round((1 - self.avg_minutes / self.baseline_minutes) * 100)

    def resume_metric(self) -> str:
        parts: list[str] = []
        if self.baseline_minutes is not None and self.avg_minutes is not None:
            faster = f" (~{self.pct_faster}% faster)" if self.pct_faster is not None else ""
            parts.append(
                f"Cut story prep from ~{self.baseline_minutes:g} min to "
                f"{self.avg_minutes:g} min{faster}"
            )
        if self.stories_approved:
            parts.append(f"{self.stories_approved} approved stories")
        parts.append(f"{self.pii_incidents} PII incidents")
        return "; ".join(parts) + "."


def summarize(events: list[dict], baseline_minutes: float | None = None) -> PilotSummary:
    summary = PilotSummary(baseline_minutes=baseline_minutes)
    started: dict[str, datetime] = {}
    completed: set[str] = set()

    for ev in events:
        name = ev.get("event")
        sid = ev.get("story_id", "")
        if name == STORY_STARTED:
            summary.stories_started += 1
            started[sid] = _parse(ev["ts"])
        elif name == STORY_APPROVED:
            summary.stories_approved += 1
        elif name == STORY_EXPORTED:
            summary.stories_exported += 1
        elif name == STORY_REJECTED:
            summary.stories_rejected += 1
        elif name == PII_INCIDENT:
            summary.pii_incidents += 1
        elif name == SATISFACTION:
            try:
                summary.satisfaction_scores.append(float(ev.get("score")))
            except (TypeError, ValueError):
                pass

        # Duration = start -> first completion (approved preferred, else exported).
        if name in (STORY_APPROVED, STORY_EXPORTED) and sid in started and sid not in completed:
            delta = (_parse(ev["ts"]) - started[sid]).total_seconds() / 60.0
            if delta >= 0:
                summary.durations_min.append(round(delta, 3))
                completed.add(sid)

    return summary


def render_markdown(summary: PilotSummary) -> str:
    lines = [
        "# Pilot Metrics Summary",
        "",
        f"- **Stories started:** {summary.stories_started}",
        f"- **Stories approved:** {summary.stories_approved}",
        f"- **Stories exported:** {summary.stories_exported}",
        f"- **Stories rejected:** {summary.stories_rejected}",
        f"- **PII incidents:** {summary.pii_incidents}",
        f"- **Avg time/story:** {summary.avg_minutes if summary.avg_minutes is not None else 'n/a'} min",
        f"- **Median time/story:** {summary.median_minutes if summary.median_minutes is not None else 'n/a'} min",
        f"- **Baseline:** {summary.baseline_minutes if summary.baseline_minutes is not None else 'n/a'} min",
        f"- **Time saved/story:** {summary.time_saved_per_story if summary.time_saved_per_story is not None else 'n/a'} min",
        f"- **Staff satisfaction (avg):** {summary.satisfaction_avg if summary.satisfaction_avg is not None else 'n/a'}",
        "",
        "## Resume metric",
        "",
        f"> {summary.resume_metric()}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize pilot metrics into the resume metric.")
    parser.add_argument("--baseline", type=float, default=None,
                        help="Baseline minutes/story before the tool (from M4 step 2).")
    parser.add_argument("--path", type=str, default=None, help="Metrics JSONL path.")
    parser.add_argument("--out", type=str, default=None, help="Write a Markdown summary here.")
    args = parser.parse_args(argv)

    events = load_events(Path(args.path) if args.path else None)
    summary = summarize(events, baseline_minutes=args.baseline)
    md = render_markdown(summary)
    print(md)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
