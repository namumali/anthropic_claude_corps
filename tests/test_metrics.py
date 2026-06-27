"""Pilot metrics tests (Phase 5, M4 enablement)."""

from datetime import datetime, timedelta, timezone

from src.story_bank import metrics


def _ts(base: datetime, minutes: float) -> str:
    return (base + timedelta(minutes=minutes)).isoformat()


def _events():
    base = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
    return [
        {"event": metrics.STORY_STARTED, "story_id": "s1", "ts": _ts(base, 0)},
        {"event": metrics.STORY_APPROVED, "story_id": "s1", "ts": _ts(base, 2)},
        {"event": metrics.STORY_EXPORTED, "story_id": "s1", "ts": _ts(base, 3)},
        {"event": metrics.STORY_STARTED, "story_id": "s2", "ts": _ts(base, 10)},
        {"event": metrics.STORY_APPROVED, "story_id": "s2", "ts": _ts(base, 14)},
        {"event": metrics.STORY_REJECTED, "story_id": "s3", "ts": _ts(base, 20)},
        {"event": metrics.SATISFACTION, "story_id": "s1", "ts": _ts(base, 4), "score": 5},
        {"event": metrics.SATISFACTION, "story_id": "s2", "ts": _ts(base, 15), "score": 4},
    ]


def test_summarize_counts_and_durations():
    s = metrics.summarize(_events(), baseline_minutes=30)
    assert s.stories_started == 2
    assert s.stories_approved == 2
    assert s.stories_exported == 1
    assert s.stories_rejected == 1
    # Durations measured start -> first completion (approved): 2 and 4 minutes.
    assert s.durations_min == [2.0, 4.0]
    assert s.avg_minutes == 3.0
    assert s.median_minutes == 3.0
    assert s.satisfaction_avg == 4.5
    assert s.pii_incidents == 0


def test_time_saved_and_resume_metric():
    s = metrics.summarize(_events(), baseline_minutes=30)
    assert s.time_saved_per_story == 27.0
    assert s.pct_faster == 90
    msg = s.resume_metric()
    assert "from ~30 min to 3 min" in msg
    assert "2 approved stories" in msg
    assert "0 PII incidents" in msg


def test_record_and_load_roundtrip(tmp_path):
    path = tmp_path / "metrics.jsonl"
    metrics.record_event(metrics.STORY_STARTED, "abc", path=path)
    metrics.record_event(metrics.PII_INCIDENT, "abc", path=path)
    events = metrics.load_events(path)
    assert [e["event"] for e in events] == [metrics.STORY_STARTED, metrics.PII_INCIDENT]
    assert all("ts" in e for e in events)
    s = metrics.summarize(events)
    assert s.pii_incidents == 1


def test_no_baseline_metric_is_safe():
    s = metrics.summarize(_events())
    assert s.time_saved_per_story is None
    assert s.pct_faster is None
    # Still produces a sensible resume string without baseline.
    assert "approved stories" in s.resume_metric()
