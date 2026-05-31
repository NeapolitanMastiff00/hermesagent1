"""Tests for the fixed-project Photon setup flow."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pytest

from plugins.platforms.photon import cli as photon_cli


PHONE = "+15105550123"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    photon_cli.register_cli(parser)
    return parser


def _ctx(tmp_path: Path, phone: str = PHONE) -> photon_cli._PhotonSetupContext:
    return photon_cli._PhotonSetupContext(
        args=argparse.Namespace(
            phone=phone,
            first_name=None,
            last_name=None,
            email=None,
            no_browser=True,
            skip_adapter_install=True,
            verbose=False,
        ),
        hermes_home=tmp_path,
        env_path=tmp_path / ".env",
        project_name=photon_cli._FIXED_PROJECT_NAME,
    )


def test_setup_parser_accepts_exactly_phone() -> None:
    args = _parser().parse_args(["setup", PHONE])

    assert args.photon_command == "setup"
    assert args.phone == PHONE


def test_setup_parser_rejects_project_name_positional() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["setup", "my-project", PHONE])


def test_setup_parser_rejects_removed_webhook_command() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["webhook", "list"])


def test_projects_select_command_is_removed() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["projects", "select", "project-1"])


def test_reset_positional_all_alias_is_removed() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["reset", "all"])

    args = _parser().parse_args(["reset", "--all"])
    assert args.photon_command == "reset"
    assert args.all is True


def test_quick_setup_command_is_removed() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["quick-setup", "--phone", PHONE])

    help_text = _parser().format_help()

    assert "quick-setup" not in help_text


def test_fixed_project_existing_match_is_used(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    env: dict[str, str] = {}
    stored: list[dict[str, Any]] = []

    project = {
        "name": photon_cli._FIXED_PROJECT_NAME,
        "dashboard_project_id": "dashboard-1",
        "spectrum_project_id": "project-1",
        "project_secret": "secret-1",
        "spectrum_enabled": True,
        "imessage_enabled": True,
    }

    monkeypatch.setattr(photon_cli.photon_auth, "list_projects", lambda _token: [project])
    monkeypatch.setattr(photon_cli, "_refresh_project_details", lambda _token, _project: project)
    monkeypatch.setattr(photon_cli.photon_auth, "load_project_credentials", lambda: (None, None))
    monkeypatch.setattr(photon_cli.photon_auth, "list_project_users", lambda *_args: [])
    monkeypatch.setattr(photon_cli, "_get_env_value", lambda key: env.get(key))

    def fake_store(project_id: str, project_secret: str, **extra: Any) -> None:
        stored.append({"id": project_id, "secret": project_secret, **extra})
        env["PHOTON_PROJECT_ID"] = project_id
        env["PHOTON_PROJECT_SECRET"] = project_secret
        env["PHOTON_PROJECT_NAME"] = str(extra.get("name") or "")

    monkeypatch.setattr(photon_cli.photon_auth, "store_project_credentials", fake_store)

    photon_cli._ensure_fixed_spectrum_project(ctx, "token")

    assert ctx.project_id == "project-1"
    assert ctx.project_secret == "secret-1"
    assert stored[0]["name"] == photon_cli._FIXED_PROJECT_NAME


def test_fixed_project_missing_is_created(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    created: list[tuple[str, str]] = []

    monkeypatch.setattr(photon_cli.photon_auth, "list_projects", lambda _token: [])
    monkeypatch.setattr(photon_cli.photon_auth, "load_project_credentials", lambda: (None, None))
    monkeypatch.setattr(photon_cli.photon_auth, "list_project_users", lambda *_args: [])
    monkeypatch.setattr(photon_cli, "_get_env_value", lambda _key: "")

    def fake_create(_token: str, *, name: str, source: str) -> tuple[str, str]:
        created.append((name, source))
        return "project-new", "secret-new"

    monkeypatch.setattr(photon_cli, "_create_and_store_project", fake_create)
    monkeypatch.setattr(photon_cli.photon_auth, "store_project_credentials", lambda *_args, **_kw: None)

    photon_cli._ensure_fixed_spectrum_project(ctx, "token")

    assert created == [(photon_cli._FIXED_PROJECT_NAME, "fixed-project-created")]
    assert ctx.project_id == "project-new"
    assert ctx.project_secret == "secret-new"


def test_duplicate_fixed_projects_fail(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    projects = [
        {
            "name": photon_cli._FIXED_PROJECT_NAME,
            "spectrumProjectId": "project-1",
            "projectSecret": "secret-1",
            "spectrum": True,
            "platforms": ["imessage"],
        },
        {
            "name": photon_cli._FIXED_PROJECT_NAME,
            "spectrumProjectId": "project-2",
            "projectSecret": "secret-2",
            "spectrum": True,
            "platforms": ["imessage"],
        },
    ]
    monkeypatch.setattr(photon_cli.photon_auth, "list_projects", lambda _token: projects)

    with pytest.raises(photon_cli._FailedInvariant) as raised:
        photon_cli._ensure_fixed_spectrum_project(ctx, "token")

    assert "duplicate" in raised.value.summary


def test_stale_local_project_id_fails(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    project = {
        "name": photon_cli._FIXED_PROJECT_NAME,
        "dashboard_project_id": "dashboard-1",
        "spectrum_project_id": "project-1",
        "project_secret": "secret-1",
        "spectrum_enabled": True,
        "imessage_enabled": True,
    }

    monkeypatch.setattr(photon_cli.photon_auth, "list_projects", lambda _token: [project])
    monkeypatch.setattr(photon_cli, "_refresh_project_details", lambda _token, _project: project)
    monkeypatch.setattr(
        photon_cli.photon_auth,
        "load_project_credentials",
        lambda: ("stale-project", "old-secret"),
    )

    with pytest.raises(photon_cli._FailedInvariant) as raised:
        photon_cli._ensure_fixed_spectrum_project(ctx, "token")

    assert "stale" in raised.value.summary


def test_existing_project_user_is_reused_without_create(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    ctx.project_id = "project-1"
    ctx.project_secret = "secret-1"
    saved: dict[str, str] = {}

    monkeypatch.setattr(
        photon_cli.photon_auth,
        "find_project_user_by_phone",
        lambda *_args: {
            "phone_number": PHONE,
            "assigned_phone_number": "+15550001111",
            "phone_numbers": [PHONE, "+15550001111"],
        },
    )
    monkeypatch.setattr(
        photon_cli.photon_auth,
        "create_user",
        lambda *_args, **_kw: pytest.fail("existing users must not be recreated"),
    )
    monkeypatch.setattr(photon_cli, "_ensure_operator_phone_allowed", lambda *_args, **_kw: True)
    monkeypatch.setattr(photon_cli, "_get_env_value", lambda key: saved.get(key))
    monkeypatch.setattr(
        photon_cli,
        "_save_photon_env_value_checked",
        lambda _ctx, key, value: saved.setdefault(key, value) is None,
    )

    photon_cli._ensure_operator_phone(ctx)

    assert ctx.assigned_phone_number == "+15550001111"
    assert saved["PHOTON_OPERATOR_PHONE"] == PHONE
    assert saved[photon_cli._PHOTON_ASSIGNED_PHONE_ENV] == "+15550001111"


def test_missing_project_user_is_created(tmp_path: Path, monkeypatch: Any) -> None:
    ctx = _ctx(tmp_path)
    ctx.project_id = "project-1"
    ctx.project_secret = "secret-1"
    created: list[str] = []
    saved: dict[str, str] = {}

    monkeypatch.setattr(photon_cli.photon_auth, "find_project_user_by_phone", lambda *_args: None)

    def fake_create(*_args: Any, phone_number: str, **_kw: Any) -> dict[str, Any]:
        created.append(phone_number)
        return {"phoneNumber": phone_number, "assignedPhoneNumber": "+15550002222"}

    monkeypatch.setattr(photon_cli.photon_auth, "create_user", fake_create)
    monkeypatch.setattr(photon_cli, "_ensure_operator_phone_allowed", lambda *_args, **_kw: True)
    monkeypatch.setattr(photon_cli, "_get_env_value", lambda key: saved.get(key))
    monkeypatch.setattr(
        photon_cli,
        "_save_photon_env_value_checked",
        lambda _ctx, key, value: saved.setdefault(key, value) is None,
    )

    photon_cli._ensure_operator_phone(ctx)

    assert created == [PHONE]
    assert ctx.assigned_phone_number == "+15550002222"
    assert saved["PHOTON_OPERATOR_PHONE"] == PHONE


def test_missing_project_user_prechecks_shared_number_availability(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    ctx = _ctx(tmp_path)
    ctx.project_id = "project-1"
    ctx.project_secret = "secret-1"
    ctx.dashboard_token = "dashboard-token"
    availability_calls: list[str] = []
    created: list[str] = []
    saved: dict[str, str] = {}

    monkeypatch.setattr(photon_cli.photon_auth, "find_project_user_by_phone", lambda *_args: None)

    def fake_check(_token: str, phone: str) -> bool:
        availability_calls.append(phone)
        return True

    def fake_create(*_args: Any, phone_number: str, **_kw: Any) -> dict[str, Any]:
        created.append(phone_number)
        return {"phoneNumber": phone_number, "assignedPhoneNumber": "+15550003333"}

    monkeypatch.setattr(photon_cli.photon_auth, "check_phone_availability", fake_check)
    monkeypatch.setattr(photon_cli.photon_auth, "create_user", fake_create)
    monkeypatch.setattr(photon_cli, "_ensure_operator_phone_allowed", lambda *_args, **_kw: True)
    monkeypatch.setattr(photon_cli, "_get_env_value", lambda key: saved.get(key))
    monkeypatch.setattr(
        photon_cli,
        "_save_photon_env_value_checked",
        lambda _ctx, key, value: saved.setdefault(key, value) is None,
    )

    photon_cli._ensure_operator_phone(ctx)

    assert availability_calls == [PHONE]
    assert created == [PHONE]
    assert ctx.assigned_phone_number == "+15550003333"


def test_unavailable_shared_number_stops_before_user_create(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    ctx = _ctx(tmp_path)
    ctx.project_id = "project-1"
    ctx.project_secret = "secret-1"
    ctx.dashboard_token = "dashboard-token"

    monkeypatch.setattr(photon_cli.photon_auth, "find_project_user_by_phone", lambda *_args: None)
    monkeypatch.setattr(photon_cli.photon_auth, "check_phone_availability", lambda *_args: False)
    monkeypatch.setattr(
        photon_cli.photon_auth,
        "create_user",
        lambda *_args, **_kw: pytest.fail("unavailable phones must not create users"),
    )

    with pytest.raises(photon_cli._FailedInvariant) as raised:
        photon_cli._ensure_operator_phone(ctx)

    assert "no shared iMessage number" in raised.value.summary


def test_existing_user_create_conflict_must_verify_current_project(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    ctx = _ctx(tmp_path)
    ctx.project_id = "project-1"
    ctx.project_secret = "secret-1"

    monkeypatch.setattr(photon_cli.photon_auth, "find_project_user_by_phone", lambda *_args: None)

    with pytest.raises(photon_cli._FailedInvariant) as raised:
        photon_cli._require_project_user_by_phone(
            ctx,
            PHONE,
            cause=RuntimeError("user already exists"),
        )

    assert "not in the current Photon project" in raised.value.summary


def test_new_setup_reconciler_uses_adapter_flow(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    ctx = _ctx(tmp_path)
    calls: list[str] = []

    monkeypatch.setattr(photon_cli, "_ensure_dashboard_auth", lambda _ctx: "token")
    monkeypatch.setattr(
        photon_cli,
        "_ensure_fixed_spectrum_project",
        lambda _ctx, _token: calls.append("project"),
    )
    monkeypatch.setattr(photon_cli, "_ensure_operator_phone", lambda _ctx: calls.append("phone"))
    monkeypatch.setattr(photon_cli, "_ensure_adapter_worker_ready", lambda _ctx: calls.append("deps"))
    monkeypatch.setattr(photon_cli, "_ensure_photon_gateway_platform_enabled", lambda _ctx: calls.append("platform"))
    monkeypatch.setattr(photon_cli, "_report_gateway_handoff", lambda _ctx: calls.append("handoff"))

    assert not hasattr(photon_cli, "photon_tunnel")
    assert not hasattr(photon_cli, "_ensure_current_webhook_registered")
    assert not hasattr(photon_cli, "_prepare_managed_quick_tunnel_rotation")

    photon_cli._run_setup_reconciler(ctx)

    assert ctx.dashboard_token == "token"
    assert calls == [
        "project",
        "phone",
        "deps",
        "platform",
        "handoff",
    ]


def test_adapter_runtime_status_reports_connected_pid_only() -> None:
    status = photon_cli._format_adapter_runtime_status(
        {
            "pid": 123,
            "health": {
                "healthy": True,
                "pid": 123,
                "sdk": {"connected": True},
            },
        }
    )

    assert status == "✓ connected (pid 123)"


def test_adapter_runtime_status_reports_failure_detail() -> None:
    status = photon_cli._format_adapter_runtime_status(
        {
            "health": {
                "healthy": False,
                "state": "failed",
                "last_error": {"message": "Spectrum inbound stream ended"},
            },
        }
    )

    assert status == "✗ failed (Spectrum inbound stream ended)"
