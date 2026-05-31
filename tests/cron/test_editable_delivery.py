from __future__ import annotations

from cron import scheduler


def test_parse_editable_delivery_at_start():
    editable, payload = scheduler._parse_editable_delivery("[HERMES_EDITABLE]\nhello")

    assert editable is True
    assert payload == "hello"


def test_parse_editable_delivery_after_cron_output_header():
    content = """# Cron Job: Demo

**Job ID:** abc

---

[HERMES_EDITABLE]
hello
"""

    editable, payload = scheduler._parse_editable_delivery(content)

    assert editable is True
    assert payload == "hello\n"


def test_parse_editable_delivery_ignores_interior_marker_without_cron_separator():
    content = "ordinary message with [HERMES_EDITABLE] text"

    editable, payload = scheduler._parse_editable_delivery(content)

    assert editable is False
    assert payload == content


def test_parse_editable_delivery_with_phase_metadata_at_start():
    editable, payload, options = scheduler._parse_editable_delivery_with_options("[HERMES_EDITABLE phase=focus-1]\nhello")

    assert editable is True
    assert payload == "hello"
    assert options == {"phase": "focus-1"}


def test_parse_editable_delivery_with_phase_metadata_after_cron_header():
    content = "# Cron Job: Demo\n\n---\n\n[HERMES_EDITABLE phase=break-1]\nhello"

    editable, payload, options = scheduler._parse_editable_delivery_with_options(content)

    assert editable is True
    assert payload == "hello"
    assert options == {"phase": "break-1"}
