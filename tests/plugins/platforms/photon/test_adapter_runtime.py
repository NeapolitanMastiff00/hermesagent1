"""Tests for the Photon adapter runtime boundary."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import MessageEvent, MessageType
from plugins.platforms.photon import adapter as photon_adapter


def _make_adapter(monkeypatch: Any, tmp_path: Path) -> photon_adapter.PhotonAdapter:
    monkeypatch.delenv("PHOTON_PROJECT_ID", raising=False)
    monkeypatch.delenv("PHOTON_PROJECT_SECRET", raising=False)
    monkeypatch.delenv("PHOTON_PROJECT_NAME", raising=False)
    monkeypatch.delenv("PHOTON_OPERATOR_PHONE", raising=False)
    monkeypatch.setattr(photon_adapter, "get_hermes_home", lambda: tmp_path)
    monkeypatch.setattr(
        photon_adapter,
        "load_project_credentials",
        lambda: ("project-id", "project-secret"),
    )
    return photon_adapter.PhotonAdapter(
        PlatformConfig(
            enabled=True,
            extra={
                "project_name": "hermes-agent",
                "operator_phone": "+15105550123",
            },
        )
    )


def test_adapter_process_env_exports_canonical_hermes_home(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    monkeypatch.delenv("HERMES_HOME", raising=False)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setattr(photon_adapter, "get_hermes_home", lambda: tmp_path)

    env = photon_adapter._adapter_process_env(
        project_id="project-id",
        project_secret="project-secret",
    )

    assert env["HERMES_HOME"] == str(tmp_path)
    assert env["PHOTON_PROJECT_ID"] == "project-id"
    assert env["PHOTON_PROJECT_SECRET"] == "project-secret"
    assert "PHOTON_SIDECAR_PORT" not in env
    assert "PHOTON_SIDECAR_BIND" not in env
    assert "PHOTON_SIDECAR_TOKEN" not in env
    assert env["PATH"] == "/usr/bin"


def test_sdk_event_normalizes_to_message_event(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    event = adapter._message_event_from_sdk_event(
        {
            "id": "msg-1",
            "timestamp": "2026-05-30T12:00:00Z",
            "space": {"id": "any;-;+15105550123", "name": "Ray"},
            "sender": {"id": "+15105550123", "name": "Ray"},
            "content": {"type": "text", "text": "hello"},
        },
        message_id="msg-1",
    )

    assert isinstance(event, MessageEvent)
    assert event.text == "hello"
    assert event.message_type is MessageType.TEXT
    assert event.message_id == "msg-1"
    assert event.source.chat_id == "any;-;+15105550123"
    assert event.source.chat_type == "dm"
    assert event.source.user_id == "+15105550123"


def test_sdk_event_dispatches_each_sdk_message(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)
    events: list[MessageEvent] = []

    async def capture(event: MessageEvent) -> None:
        events.append(event)

    monkeypatch.setattr(adapter, "handle_message", capture)

    payload = {
        "id": "msg-1",
        "space": {"id": "any;-;+15105550123"},
        "sender": {"id": "+15105550123"},
        "content": {"type": "text", "text": "once"},
    }
    asyncio.run(adapter._handle_sdk_event(payload))
    asyncio.run(adapter._handle_sdk_event(payload))

    assert [event.text for event in events] == ["once", "once"]


def test_send_builds_sdk_payload_and_maps_success(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_request(command: str, payload: dict[str, Any], **_kwargs: Any) -> dict[str, Any]:
        calls.append((command, payload))
        return {"messageId": "sent-1", "raw": {"id": "sent-1"}}

    monkeypatch.setattr(adapter, "_sdk_request", fake_request)

    result = asyncio.run(adapter.send("any;-;+15105550123", "hi", reply_to="msg-1"))

    assert result.success is True
    assert result.message_id == "sent-1"
    assert result.raw_response == {"id": "sent-1"}
    assert calls == [
        (
            "send",
            {"spaceId": "any;-;+15105550123", "text": "hi", "replyTo": "msg-1"},
        )
    ]


def test_send_maps_retryable_sdk_failure(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    async def fake_request(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise photon_adapter.RetryableAdapterError(
            "SDK_SESSION_UNAVAILABLE",
            "session unavailable",
        )

    monkeypatch.setattr(adapter, "_sdk_request", fake_request)

    result = asyncio.run(adapter.send("any;-;+15105550123", "hi"))

    assert result.success is False
    assert result.retryable is True
    assert result.error == "session unavailable"


def test_send_maps_unavailable_adapter_as_retryable(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    async def fake_request(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise photon_adapter.AdapterUnavailableError()

    monkeypatch.setattr(adapter, "_sdk_request", fake_request)

    result = asyncio.run(adapter.send("any;-;+15105550123", "hi"))

    assert result.success is False
    assert result.retryable is True
    assert result.error == "Photon Spectrum adapter is not running"


def test_send_maps_permanent_sdk_failure_without_retry(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    async def fake_request(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise photon_adapter.PermanentAdapterError("BAD_PAYLOAD", "bad payload")

    monkeypatch.setattr(adapter, "_sdk_request", fake_request)

    result = asyncio.run(adapter.send("any;-;+15105550123", "hi"))

    assert result.success is False
    assert result.retryable is False
    assert result.error == "bad payload"


def test_send_rejects_bad_payload_without_retry(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    result = asyncio.run(adapter.send("", "hi"))

    assert result.success is False
    assert result.retryable is False
    assert "chat_id" in (result.error or "")


def test_worker_stdout_ignores_invalid_json_and_keeps_reading(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    class FakeStdout:
        def __init__(self) -> None:
            self._lines = [
                b"not-json\n",
                b'{"type":"ready","startedAt":"2026-05-30T12:00:00+00:00"}\n',
                b"",
            ]

        async def readline(self) -> bytes:
            return self._lines.pop(0)

    class FakeProc:
        stdout = FakeStdout()

    async def run() -> None:
        adapter._worker_ready = asyncio.get_running_loop().create_future()
        await adapter._read_worker_stdout(FakeProc())  # type: ignore[arg-type]

    asyncio.run(run())

    assert adapter._adapter_state == "connected"
    assert adapter._sdk_connected is True


def test_stream_error_marks_failed(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)
    adapter._running = True

    asyncio.run(
        adapter._handle_worker_message(
            {
                "type": "stream_error",
                "error": {
                    "code": "STREAM_ENDED",
                    "message": "ended",
                    "retryable": True,
                },
            }
        )
    )

    assert adapter._adapter_state == "failed"
    assert adapter._sdk_connected is False
    assert adapter.is_connected is False
    assert adapter._last_error is not None
    assert adapter._last_error["code"] == "STREAM_ENDED"


def test_stream_error_fails_pending_requests(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    async def run() -> None:
        pending = asyncio.get_running_loop().create_future()
        adapter._pending_requests["req-1"] = pending
        await adapter._handle_worker_message(
            {
                "type": "stream_error",
                "error": {
                    "code": "STREAM_ENDED",
                    "message": "ended",
                    "retryable": True,
                },
            }
        )

        assert pending.done()
        with pytest.raises(photon_adapter.RetryableAdapterError):
            await pending

    asyncio.run(run())


def test_worker_exit_marks_failed(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)
    adapter._running = True

    class FakeProc:
        pid = 123
        returncode = 12

        async def wait(self) -> int:
            return 12

    proc = FakeProc()
    adapter._worker_proc = proc  # type: ignore[assignment]

    asyncio.run(adapter._watch_worker_exit(proc))  # type: ignore[arg-type]

    assert adapter._adapter_state == "failed"
    assert adapter._sdk_connected is False
    assert adapter.is_connected is False
    assert adapter._last_error is not None
    assert adapter._last_error["code"] == "SDK_WORKER_EXITED"


def test_worker_exit_fails_pending_requests(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    class FakeProc:
        pid = 123
        returncode = 12

        async def wait(self) -> int:
            return 12

    async def run() -> None:
        pending = asyncio.get_running_loop().create_future()
        adapter._pending_requests["req-1"] = pending
        proc = FakeProc()
        adapter._worker_proc = proc  # type: ignore[assignment]

        await adapter._watch_worker_exit(proc)  # type: ignore[arg-type]

        assert pending.done()
        with pytest.raises(photon_adapter.RetryableAdapterError):
            await pending

    asyncio.run(run())


def test_runtime_state_is_current_home_adapter_status(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    adapter = _make_adapter(monkeypatch, tmp_path)

    class FakeProc:
        pid = 456
        returncode = None

    adapter._worker_proc = FakeProc()  # type: ignore[assignment]
    adapter._sdk_connected = True
    adapter._adapter_state = "connected"
    adapter._started_at = "2026-05-30T12:00:00+00:00"

    adapter._write_adapter_runtime_state()
    state = photon_adapter.read_adapter_runtime_state()

    assert state["pid"] == 456
    assert state["project_id"] == "project-id"
    assert state["operator_phone"] == "+15105550123"
    assert state["health"]["healthy"] is True
    assert state["health"]["sdk"]["connected"] is True
