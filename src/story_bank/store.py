"""Local persistence — redacted stories only (PRD §6, §12).

A small SQLite store that persists the **redacted** story export (the §6.2 JSON)
plus provenance, and an optional audit log of reviewer actions. Raw
``source_text`` is never written — only category-level redaction summaries and
the generated variants are stored.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .export import build_export
from .schema import RedactionResult, Story

DEFAULT_DB_PATH = settings.metrics_path.parent / "story_bank.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stories (
    id           TEXT PRIMARY KEY,
    status       TEXT NOT NULL,
    source_hash  TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    export_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id  TEXT NOT NULL,
    action    TEXT NOT NULL,
    actor     TEXT,
    ts        TEXT NOT NULL
);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    with closing(_connect(db_path)) as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


def save_story(
    story: Story,
    redaction: RedactionResult | None = None,
    *,
    db_path: Path | str | None = None,
    actor: str | None = None,
) -> str:
    """Persist the redacted export for a story (insert or update). Returns its id."""
    export = build_export(story, redaction)
    payload = json.dumps(export)
    now = _utcnow()
    with closing(_connect(db_path)) as conn:
        conn.executescript(_SCHEMA)
        existing = conn.execute("SELECT id FROM stories WHERE id = ?", (story.id,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE stories SET status=?, source_hash=?, updated_at=?, export_json=? WHERE id=?",
                (story.status.value, story.provenance.source_hash, now, payload, story.id),
            )
            action = "update"
        else:
            conn.execute(
                "INSERT INTO stories (id, status, source_hash, created_at, updated_at, export_json)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (story.id, story.status.value, story.provenance.source_hash, now, now, payload),
            )
            action = "create"
        conn.execute(
            "INSERT INTO audit_log (story_id, action, actor, ts) VALUES (?, ?, ?, ?)",
            (story.id, action, actor or story.provenance.reviewer, now),
        )
        conn.commit()
    return story.id


def get_story(story_id: str, *, db_path: Path | str | None = None) -> dict | None:
    with closing(_connect(db_path)) as conn:
        conn.executescript(_SCHEMA)
        row = conn.execute("SELECT export_json FROM stories WHERE id = ?", (story_id,)).fetchone()
        return json.loads(row["export_json"]) if row else None


def list_stories(*, db_path: Path | str | None = None) -> list[dict]:
    with closing(_connect(db_path)) as conn:
        conn.executescript(_SCHEMA)
        rows = conn.execute(
            "SELECT id, status, source_hash, created_at, updated_at FROM stories ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]


def get_audit_log(story_id: str, *, db_path: Path | str | None = None) -> list[dict]:
    with closing(_connect(db_path)) as conn:
        conn.executescript(_SCHEMA)
        rows = conn.execute(
            "SELECT action, actor, ts FROM audit_log WHERE story_id = ? ORDER BY id", (story_id,)
        ).fetchall()
        return [dict(r) for r in rows]
