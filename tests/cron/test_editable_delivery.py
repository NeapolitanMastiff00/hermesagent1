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
