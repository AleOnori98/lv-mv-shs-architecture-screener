"""IEEE standards catalogue shared by the page and docs/IEEE_STANDARDS.md."""
from __future__ import annotations

from pathlib import Path

from core.standards import STANDARDS, STATUS_ORDER, standards_table

DOC = Path(__file__).resolve().parent.parent / "docs" / "IEEE_STANDARDS.md"


def test_every_entry_is_complete_and_has_a_known_status():
    for s in STANDARDS:
        assert {"id", "topic", "use", "status", "where"} <= set(s)
        assert s["status"] in STATUS_ORDER


def test_validated_entries_come_first():
    assert standards_table().iloc[0]["status"] == "Validated"


def test_docs_list_every_catalogue_entry():
    text = DOC.read_text(encoding="utf-8")
    for s in STANDARDS:
        assert s["id"] in text, f"{s['id']} missing from docs/IEEE_STANDARDS.md"
