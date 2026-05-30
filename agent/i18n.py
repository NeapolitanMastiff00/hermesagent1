"""Internationalization (i18n) support for Hermes Agent.

Provides a lightweight translation overlay for user-facing CLI/UI text.
The agent's internal prompts and tool descriptions remain in English for
LLM consumption; only the display layer is translated.

Design:
  - Language packs are YAML files in ``~/.hermes/locales/<lang>.yaml``
  - The active language is set via ``config.yaml`` → ``locale.language``
  - ``t(key, default)`` returns the translated string, falling back to
    *default* (the hardcoded English) when no translation exists
  - Zero-config: if no locale is set or no pack file exists, every call
    returns its *default* unchanged — the codebase behaves identically
    to the untranslated version

Usage::

    from agent.i18n import t

    # In commands.py — wrap the English description
    description=t("cmd.new", "Start a new session (fresh session ID + history)")

    # In cli.py — wrap UI messages
    _cprint(t("ui.tip", "Tip: Just type your message to chat with Hermes!"))
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Dict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------

_translations: Dict[str, str] = {}
_locale_loaded: bool = False
_locale_code: str = "en"
_lock = threading.Lock()


def _get_locale_from_config() -> str:
    """Read locale.language from config.yaml without importing heavy deps."""
    try:
        from hermes_constants import get_hermes_home
        config_path = get_hermes_home() / "config.yaml"
        if not config_path.exists():
            return "en"
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        locale_cfg = cfg.get("locale") or {}
        return str(locale_cfg.get("language", "en")).strip() or "en"
    except Exception:
        return "en"


def _load_translations(locale_code: str) -> Dict[str, str]:
    """Load a language pack YAML file.

    Search order:
      1. ``~/.hermes/locales/<lang>.yaml`` (user overrides)
      2. ``<repo>/locales/<lang>.yaml`` (bundled defaults, if present)

    The YAML file should be a flat dict of ``dotted.key: translated_string``
    pairs.  Nested dicts are flattened automatically::

        # locales/zh-CN.yaml
        cmd:
          new: "开始新会话（新的会话 ID + 历史）"
          clear: "清屏并开始新会话"
        ui:
          tip: "提示：直接输入消息即可与 Hermes 对话！"

    Becomes::

        {"cmd.new": "开始新会话（新的会话 ID + 历史）", ...}
    """
    if locale_code == "en":
        return {}  # English is the built-in default — no pack needed

    import yaml

    # Search user dir first, then repo-bundled locales
    try:
        from hermes_constants import get_hermes_home
        user_path = get_hermes_home() / "locales" / f"{locale_code}.yaml"
    except Exception:
        user_path = None

    repo_path = Path(__file__).resolve().parent.parent / "locales" / f"{locale_code}.yaml"

    for pack_path in [user_path, repo_path]:
        if pack_path and pack_path.exists():
            try:
                with open(pack_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                result = _flatten_dict(data)
                logger.debug("i18n: loaded %d entries from %s", len(result), pack_path)
                return result
            except Exception as exc:
                logger.warning("Failed to load locale '%s' from %s: %s",
                               locale_code, pack_path, exc)

    logger.debug("Locale pack not found: %s", locale_code)
    return {}


def _flatten_dict(d: dict, prefix: str = "") -> Dict[str, str]:
    """Recursively flatten a nested dict into dotted-key → value pairs.

    Non-string leaf values (int, float, bool) are converted to strings.
    """
    result: Dict[str, str] = {}
    for key, value in d.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            result.update(_flatten_dict(value, full_key))
        elif isinstance(value, str):
            result[full_key] = value
        elif isinstance(value, (int, float, bool)):
            result[full_key] = str(value)
        # None and other types are silently skipped
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def t(key: str, default: str = "") -> str:
    """Translate a UI string by its dotted key.

    Parameters
    ----------
    key:
        Dotted translation key, e.g. ``"cmd.new"``, ``"ui.tip"``.
    default:
        The hardcoded English fallback.  Returned when no translation
        is available for the active locale.

    Returns
    -------
    str
        The translated string, or *default* if no translation exists.
        If *default* is empty and no translation exists, returns *key*.
        Never raises — returns *default* on any internal error.
    """
    global _locale_loaded, _translations, _locale_code

    if not _locale_loaded:
        with _lock:
            if not _locale_loaded:  # double-check
                try:
                    _locale_code = _get_locale_from_config()
                    _translations = _load_translations(_locale_code)
                    if _translations:
                        logger.info("i18n: loaded %d translations for '%s'",
                                    len(_translations), _locale_code)
                except Exception as exc:
                    logger.warning("i18n: initialization failed: %s", exc)
                    _locale_code = "en"
                    _translations = {}
                _locale_loaded = True

    return _translations.get(key, default if default else key)


def get_locale() -> str:
    """Return the active locale code (e.g. ``'zh-CN'``, ``'en'``)."""
    if not _locale_loaded:
        _ = t("_init")  # trigger lazy load
    return _locale_code


def reload_translations() -> None:
    """Force-reload translations (e.g. after config change)."""
    global _locale_loaded, _translations, _locale_code
    with _lock:
        try:
            _locale_code = _get_locale_from_config()
            _translations = _load_translations(_locale_code)
        except Exception as exc:
            logger.warning("i18n: reload failed: %s", exc)
            _locale_code = "en"
            _translations = {}
        _locale_loaded = True
    logger.info("i18n: reloaded for '%s' (%d entries)",
                _locale_code, len(_translations))


def available_locales() -> list[str]:
    """List locale codes that have a pack file in ``~/.hermes/locales/``."""
    codes: set[str] = set()
    try:
        from hermes_constants import get_hermes_home
        user_dir = get_hermes_home() / "locales"
        if user_dir.exists():
            codes.update(p.stem for p in user_dir.glob("*.yaml") if p.is_file())
    except Exception:
        pass
    # Also check repo-bundled locales
    repo_dir = Path(__file__).resolve().parent.parent / "locales"
    if repo_dir.exists():
        codes.update(p.stem for p in repo_dir.glob("*.yaml") if p.is_file())
    return sorted(codes)
