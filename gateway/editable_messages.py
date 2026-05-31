"""SQLite-backed state for editable gateway messages.

Small, profile-local persistence used by cron/status jobs that update a single
Discord/Telegram/etc. message in place across ticks and gateway restarts.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:
    from hermes_cli.config import get_hermes_home
except Exception:  # pragma: no cover
    def get_hermes_home() -> Path:
        return Path.home() / ".hermes"

DB_PATH = get_hermes_home() / "state" / "gateway.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS editable_messages (
  id TEXT PRIMARY KEY,
  owner_kind TEXT NOT NULL,
  owner_id TEXT NOT NULL,
  platform TEXT NOT NULL,
  chat_id TEXT NOT NULL,
  thread_id TEXT,
  message_id TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  completed_at TEXT,
  tick_count INTEGER NOT NULL DEFAULT 0,
  last_content_hash TEXT,
  last_error TEXT,
  payload_json TEXT
);

CREATE INDEX IF NOT EXISTS editable_messages_owner_target
ON editable_messages(owner_kind, owner_id, platform, chat_id, thread_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def content_hash(content: str) -> str:
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


@contextmanager
def connect(db_path: Optional[Path] = None):
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def key(owner_kind: str, owner_id: str, platform: str, chat_id: str, thread_id: str | None = None) -> str:
    raw = "\x1f".join([owner_kind, owner_id, platform, chat_id, thread_id or ""])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def get(owner_kind: str, owner_id: str, platform: str, chat_id: str, thread_id: str | None = None) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM editable_messages
            WHERE owner_kind=? AND owner_id=? AND platform=? AND chat_id=? AND ifnull(thread_id,'')=ifnull(?,'')
            """,
            (owner_kind, owner_id, platform, chat_id, thread_id),
        ).fetchone()
        return dict(row) if row else None


def upsert(
    *,
    owner_kind: str,
    owner_id: str,
    platform: str,
    chat_id: str,
    message_id: str,
    thread_id: str | None = None,
    state: str = "active",
    content: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ts = now_iso()
    row_id = key(owner_kind, owner_id, platform, chat_id, thread_id)
    h = content_hash(content) if content is not None else None
    payload_json = json.dumps(payload, sort_keys=True) if payload is not None else None
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO editable_messages
              (id, owner_kind, owner_id, platform, chat_id, thread_id, message_id, state,
               created_at, updated_at, tick_count, last_content_hash, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              message_id=excluded.message_id,
              state=excluded.state,
              updated_at=excluded.updated_at,
              last_content_hash=coalesce(excluded.last_content_hash, editable_messages.last_content_hash),
              payload_json=coalesce(excluded.payload_json, editable_messages.payload_json),
              last_error=NULL
            """,
            (row_id, owner_kind, owner_id, platform, chat_id, thread_id, message_id, state, ts, ts, h, payload_json),
        )
    return get(owner_kind, owner_id, platform, chat_id, thread_id) or {}


def mark_tick(owner_kind: str, owner_id: str, platform: str, chat_id: str, thread_id: str | None, content: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE editable_messages
            SET tick_count=tick_count+1, updated_at=?, last_content_hash=?
            WHERE owner_kind=? AND owner_id=? AND platform=? AND chat_id=? AND ifnull(thread_id,'')=ifnull(?,'')
            """,
            (now_iso(), content_hash(content), owner_kind, owner_id, platform, chat_id, thread_id),
        )


def mark_error(owner_kind: str, owner_id: str, platform: str, chat_id: str, thread_id: str | None, error: str, *, state: str = "failed") -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE editable_messages
            SET state=?, updated_at=?, last_error=?
            WHERE owner_kind=? AND owner_id=? AND platform=? AND chat_id=? AND ifnull(thread_id,'')=ifnull(?,'')
            """,
            (state, now_iso(), str(error)[:1000], owner_kind, owner_id, platform, chat_id, thread_id),
        )


def mark_completed(owner_kind: str, owner_id: str, platform: str, chat_id: str, thread_id: str | None = None) -> None:
    ts = now_iso()
    with connect() as conn:
        conn.execute(
            """
            UPDATE editable_messages
            SET state='completed', updated_at=?, completed_at=?
            WHERE owner_kind=? AND owner_id=? AND platform=? AND chat_id=? AND ifnull(thread_id,'')=ifnull(?,'')
            """,
            (ts, ts, owner_kind, owner_id, platform, chat_id, thread_id),
        )
