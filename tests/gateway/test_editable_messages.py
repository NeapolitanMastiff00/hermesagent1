from __future__ import annotations

from gateway import editable_messages


def test_editable_message_state_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "gateway.sqlite3"
    monkeypatch.setattr(editable_messages, "DB_PATH", db_path)

    editable_messages.upsert(
        owner_kind="cron_job",
        owner_id="job-1",
        platform="discord",
        chat_id="channel-1",
        thread_id=None,
        message_id="message-1",
        content="first",
        payload={"job_name": "demo"},
    )

    row = editable_messages.get("cron_job", "job-1", "discord", "channel-1", None)
    assert row is not None
    assert row["message_id"] == "message-1"
    assert row["state"] == "active"
    assert row["tick_count"] == 0

    editable_messages.mark_tick("cron_job", "job-1", "discord", "channel-1", None, "second")
    row = editable_messages.get("cron_job", "job-1", "discord", "channel-1", None)
    assert row["tick_count"] == 1

    editable_messages.mark_error("cron_job", "job-1", "discord", "channel-1", None, "message not found", state="fallback")
    row = editable_messages.get("cron_job", "job-1", "discord", "channel-1", None)
    assert row["state"] == "fallback"
    assert row["last_error"] == "message not found"
