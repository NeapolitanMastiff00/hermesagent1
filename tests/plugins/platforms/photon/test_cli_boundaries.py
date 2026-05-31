"""Tests for Photon CLI setup boundaries."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pytest

from plugins.platforms.photon import cli as photon_cli


def _ctx(tmp_path: Path) -> photon_cli._PhotonSetupContext:
    return photon_cli._PhotonSetupContext(
        args=argparse.Namespace(verbose=False),
        hermes_home=tmp_path,
        env_path=tmp_path / ".env",
        project_name=photon_cli._FIXED_PROJECT_NAME,
        project_id="project-id",
        project_secret="project-secret",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    photon_cli.register_cli(parser)
    return parser


def test_webhook_command_surface_is_removed() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["webhook", "list"])

    assert not hasattr(photon_cli, "photon_tunnel")
    assert not hasattr(photon_cli, "_cmd_webhook")
    assert not hasattr(photon_cli, "_ensure_current_webhook_registered")


def test_primary_setup_reconciler_stays_inside_photon_boundary(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    ctx = _ctx(tmp_path)
    calls: list[str] = []

    def record(name: str):
        def _inner(*_args: Any, **_kwargs: Any) -> Any:
            calls.append(name)
            if name == "dashboard-auth":
                return "dashboard-token"
            return None

        return _inner

    monkeypatch.setattr(photon_cli, "_ensure_dashboard_auth", record("dashboard-auth"))
    monkeypatch.setattr(
        photon_cli,
        "_ensure_fixed_spectrum_project",
        record("fixed-spectrum-project"),
    )
    monkeypatch.setattr(photon_cli, "_ensure_operator_phone", record("operator-phone"))
    monkeypatch.setattr(
        photon_cli,
        "_ensure_adapter_worker_ready",
        record("adapter-worker-ready"),
    )
    monkeypatch.setattr(
        photon_cli,
        "_ensure_photon_gateway_platform_enabled",
        record("platform-enabled"),
    )
    monkeypatch.setattr(photon_cli, "_report_gateway_handoff", record("gateway-handoff"))

    photon_cli._run_setup_reconciler(ctx)

    assert calls == [
        "dashboard-auth",
        "fixed-spectrum-project",
        "operator-phone",
        "adapter-worker-ready",
        "platform-enabled",
        "gateway-handoff",
    ]
    assert ctx.runtime_secrets_changed is False


def test_interactive_setup_runs_setup_without_existing_token_or_project(
    monkeypatch: Any,
) -> None:
    captured: list[argparse.Namespace] = []

    monkeypatch.setattr(photon_cli, "_interactive_setup_already_configured", lambda: False)
    monkeypatch.setattr(photon_cli, "print_incomplete_setup_guidance", lambda: None)

    def fake_cmd_setup(args: argparse.Namespace) -> int:
        captured.append(args)
        return 0

    monkeypatch.setattr(photon_cli, "_cmd_setup", fake_cmd_setup)

    photon_cli.interactive_setup()

    assert len(captured) == 1
    assert captured[0].phone is None
    assert captured[0].no_browser is False


def test_interactive_setup_reconfigure_prompt_shows_current_binding(
    monkeypatch: Any,
) -> None:
    import hermes_cli.cli_output as cli_output

    prompts: list[str] = []
    info_messages: list[str] = []

    monkeypatch.setattr(photon_cli, "_interactive_setup_already_configured", lambda: True)
    monkeypatch.setattr(
        photon_cli,
        "_get_env_value",
        lambda key: {
            "PHOTON_OPERATOR_PHONE": "+15105550123",
            photon_cli._PHOTON_ASSIGNED_PHONE_ENV: "+15550001111",
        }.get(key),
    )
    monkeypatch.setattr(cli_output, "print_info", lambda message: info_messages.append(message))

    def fake_prompt_yes_no(question: str, default: bool = True) -> bool:
        prompts.append(question)
        assert default is False
        return False

    monkeypatch.setattr(cli_output, "prompt_yes_no", fake_prompt_yes_no)
    monkeypatch.setattr(
        photon_cli,
        "_cmd_setup",
        lambda _args: pytest.fail("declining reconfigure must not run setup"),
    )

    photon_cli.interactive_setup()

    assert info_messages == [
        (
            "Photon iMessage is already configured: operator +15105550123; "
            "assigned Photon number +15550001111."
        )
    ]
    assert prompts == [
        (
            "Reconfigure Photon iMessage bound to operator +15105550123; "
            "assigned Photon number +15550001111?"
        )
    ]


def test_registered_platform_setup_fn_enters_interactive_setup(
    monkeypatch: Any,
) -> None:
    from plugins.platforms.photon import adapter as photon_adapter

    platforms: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    captured: list[argparse.Namespace] = []

    class FakePluginContext:
        def register_platform(self, **kwargs: Any) -> None:
            platforms.append(kwargs)

        def register_cli_command(self, **kwargs: Any) -> None:
            commands.append(kwargs)

    monkeypatch.setattr(photon_cli, "_interactive_setup_already_configured", lambda: False)
    monkeypatch.setattr(photon_cli, "print_incomplete_setup_guidance", lambda: None)

    def fake_cmd_setup(args: argparse.Namespace) -> int:
        captured.append(args)
        return 0

    monkeypatch.setattr(photon_cli, "_cmd_setup", fake_cmd_setup)

    photon_adapter.register(FakePluginContext())
    platforms[0]["setup_fn"]()

    assert platforms[0]["name"] == "photon"
    assert commands[0]["name"] == "photon"
    assert len(captured) == 1
    assert captured[0].phone is None


def test_photon_cli_does_not_import_gateway_lifecycle_internals() -> None:
    source = Path(photon_cli.__file__).read_text(encoding="utf-8")
    forbidden = [
        "from hermes_cli import gateway",
        "gateway_cli.",
        "from gateway.config",
        "load_gateway_config",
        "from gateway import status",
        "from gateway.status import",
        "_get_runtime_status_path",
        "_run_systemctl",
        "launchd_restart",
        "systemd_restart",
        "launchd_start",
        "systemd_start",
        "gateway_windows",
        "is_gateway_running",
        "read_runtime_status",
    ]

    for needle in forbidden:
        assert needle not in source
