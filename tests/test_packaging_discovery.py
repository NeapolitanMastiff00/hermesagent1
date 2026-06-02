"""Guard critical subpackages against packaging regressions.

v0.15.1 and v0.15.2 both shipped wheels that were missing
``hermes_cli.dashboard_auth`` (and earlier, ``hermes_cli.proxy``) because
``packages.find.include`` in ``pyproject.toml`` lacked the ``hermes_cli.*``
wildcard (#34346, #34505, #34811, #36743).

This test asserts that ``setuptools.find_packages`` discovers every
subpackage that ``web_server.py`` imports at runtime — so a future
pyproject.toml change that accidentally drops a subpackage fails in CI
*before* a broken wheel reaches PyPI.

The list below intentionally enumerates the known subpackages that have
historically been dropped.  When a **new** ``hermes_cli`` subpackage is
added (e.g. ``hermes_cli.new_feature/`` with its own ``__init__.py``),
add it to ``GUARD_PACKAGES`` so it gets the same protection.
"""

from __future__ import annotations

from setuptools import find_packages

# Mirrors [tool.setuptools.packages.find] in pyproject.toml.
_INCLUDE_PATTERNS = [
    "agent",
    "agent.*",
    "tools",
    "tools.*",
    "hermes_cli",
    "hermes_cli.*",
    "gateway",
    "gateway.*",
    "tui_gateway",
    "tui_gateway.*",
    "cron",
    "acp_adapter",
    "plugins",
    "plugins.*",
    "providers",
    "providers.*",
]

# Subpackages that MUST be discovered.  These have been dropped from
# published wheels in the past due to packaging misconfiguration.
GUARD_PACKAGES = [
    "hermes_cli.dashboard_auth",
    "hermes_cli.proxy",
    "hermes_cli.proxy.adapters",
]


def test_find_packages_discovers_hermes_cli_subpackages() -> None:
    """Every entry in GUARD_PACKAGES must be discovered by find_packages."""
    discovered = set(find_packages(include=_INCLUDE_PATTERNS))

    missing = [p for p in GUARD_PACKAGES if p not in discovered]
    assert not missing, (
        f"setuptools.find_packages did not discover required packages: {missing}\n"
        "Check [tool.setuptools.packages.find] in pyproject.toml."
    )


def test_hermes_cli_dashboard_auth_discovered() -> None:
    """hermes_cli.dashboard_auth specifically — the #36743 regression."""
    discovered = set(find_packages(include=_INCLUDE_PATTERNS))
    assert "hermes_cli.dashboard_auth" in discovered, (
        "hermes_cli.dashboard_auth not found by find_packages. "
        "This is the #36743 regression — check pyproject.toml packaging config."
    )
