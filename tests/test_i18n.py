"""Tests for agent/i18n.py — internationalization support."""

from __future__ import annotations

import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_locale(tmp_home: Path, lang: str, content: str) -> Path:
    """Write a locale YAML file under tmp_home/locales/."""
    locales_dir = tmp_home / "locales"
    locales_dir.mkdir(parents=True, exist_ok=True)
    path = locales_dir / f"{lang}.yaml"
    path.write_text(textwrap.dedent(content), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# _flatten_dict
# ---------------------------------------------------------------------------

class TestFlattenDict:
    """Tests for the dict-flattening helper."""

    def test_flat_dict(self):
        from agent.i18n import _flatten_dict
        assert _flatten_dict({"a": "1", "b": "2"}) == {"a": "1", "b": "2"}

    def test_nested_dict(self):
        from agent.i18n import _flatten_dict
        data = {"cmd": {"new": "New session", "clear": "Clear"}}
        result = _flatten_dict(data)
        assert result == {"cmd.new": "New session", "cmd.clear": "Clear"}

    def test_deeply_nested(self):
        from agent.i18n import _flatten_dict
        data = {"a": {"b": {"c": "deep"}}}
        assert _flatten_dict(data) == {"a.b.c": "deep"}

    def test_int_values_converted(self):
        from agent.i18n import _flatten_dict
        data = {"port": 3306, "debug": True, "rate": 1.5}
        result = _flatten_dict(data)
        assert result == {"port": "3306", "debug": "True", "rate": "1.5"}

    def test_none_values_skipped(self):
        from agent.i18n import _flatten_dict
        data = {"a": "ok", "b": None}
        result = _flatten_dict(data)
        assert result == {"a": "ok"}

    def test_empty_dict(self):
        from agent.i18n import _flatten_dict
        assert _flatten_dict({}) == {}


# ---------------------------------------------------------------------------
# t() — translation function
# ---------------------------------------------------------------------------

class TestTranslationFunction:
    """Tests for the t() public API."""

    def test_returns_default_when_no_locale(self):
        from agent.i18n import t
        with patch.dict("agent.i18n.__dict__", {
            "_locale_loaded": True, "_translations": {}
        }):
            result = t("cmd.new", "Start a new session")
            assert result == "Start a new session"

    def test_returns_key_when_no_default(self):
        from agent.i18n import t
        with patch.dict("agent.i18n.__dict__", {
            "_locale_loaded": True, "_translations": {}
        }):
            result = t("nonexistent.key")
            assert result == "nonexistent.key"

    def test_returns_translation_when_available(self):
        from agent.i18n import t
        with patch.dict("agent.i18n.__dict__", {
            "_locale_loaded": True, "_translations": {"cmd.new": "新会话"}
        }):
            result = t("cmd.new", "Start a new session")
            assert result == "新会话"

    def test_returns_default_for_missing_key(self):
        from agent.i18n import t
        with patch.dict("agent.i18n.__dict__", {
            "_locale_loaded": True, "_translations": {"cmd.new": "新会话"}
        }):
            result = t("cmd.clear", "Clear screen")
            assert result == "Clear screen"


# ---------------------------------------------------------------------------
# _load_translations
# ---------------------------------------------------------------------------

class TestLoadTranslations:
    """Tests for locale file loading."""

    def test_loads_user_locale(self, tmp_path):
        from agent.i18n import _load_translations
        _write_locale(tmp_path, "zh-CN", 'cmd:\n  new: "新会话"\n')
        with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
            result = _load_translations("zh-CN")
        assert result["cmd.new"] == "新会话"

    def test_returns_empty_for_en(self):
        from agent.i18n import _load_translations
        result = _load_translations("en")
        assert result == {}

    def test_returns_empty_for_missing_locale(self, tmp_path):
        from agent.i18n import _load_translations
        with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
            # Use a locale code that doesn't exist anywhere
            result = _load_translations("xx-nonexistent-locale")
        assert result == {}

    def test_handles_corrupt_yaml(self, tmp_path):
        from agent.i18n import _load_translations
        locales_dir = tmp_path / "locales"
        locales_dir.mkdir(parents=True, exist_ok=True)
        (locales_dir / "bad.yaml").write_text("{{invalid yaml", encoding="utf-8")
        with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
            result = _load_translations("bad")
        assert result == {}


# ---------------------------------------------------------------------------
# reload_translations
# ---------------------------------------------------------------------------

class TestReloadTranslations:
    """Tests for hot-reload functionality."""

    def test_reload_picks_up_new_file(self, tmp_path):
        from agent.i18n import reload_translations, t
        _write_locale(tmp_path, "test-reload", 'ui:\n  tip: "测试提示"\n')
        with patch("agent.i18n._get_locale_from_config", return_value="test-reload"):
            with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
                reload_translations()
                result = t("ui.tip", "default")
        assert result == "测试提示"

    def test_reload_handles_error_gracefully(self):
        from agent.i18n import reload_translations, t
        with patch("agent.i18n._get_locale_from_config", side_effect=Exception("boom")):
            reload_translations()
            result = t("any.key", "fallback")
        assert result == "fallback"


# ---------------------------------------------------------------------------
# available_locales
# ---------------------------------------------------------------------------

class TestAvailableLocales:
    """Tests for locale discovery."""

    def test_finds_locale_files(self, tmp_path):
        from agent.i18n import available_locales
        _write_locale(tmp_path, "zh-CN", "cmd:\n  new: test\n")
        _write_locale(tmp_path, "ja", "cmd:\n  new: test\n")
        with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
            locales = available_locales()
        assert "zh-CN" in locales
        assert "ja" in locales

    def test_empty_when_no_dir(self, tmp_path):
        from agent.i18n import available_locales
        with patch("hermes_constants.get_hermes_home", return_value=tmp_path):
            locales = available_locales()
        assert isinstance(locales, list)


# ---------------------------------------------------------------------------
# translate_cmd_desc (from commands.py)
# ---------------------------------------------------------------------------

class TestTranslateCmdDesc:
    """Tests for the commands.py helper."""

    def test_returns_default_when_i18n_unavailable(self):
        """translate_cmd_desc returns default if i18n module can't be imported."""
        import hermes_cli.commands as cmd_mod
        original = getattr(cmd_mod, "t", None)
        # Temporarily make the import fail by patching
        with patch.dict("sys.modules", {"agent.i18n": None}):
            # Force re-import to fail
            result = cmd_mod.translate_cmd_desc("new", "Start a new session")
        assert result == "Start a new session"

    def test_returns_translated_value(self):
        from hermes_cli.commands import translate_cmd_desc
        from agent.i18n import t
        with patch("agent.i18n._locale_loaded", True):
            with patch("agent.i18n._translations", {"cmd.new": "新会话"}):
                result = translate_cmd_desc("new", "Start a new session")
        assert result == "新会话"
