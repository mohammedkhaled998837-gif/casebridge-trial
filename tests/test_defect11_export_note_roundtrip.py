"""Location and board-member notes must survive export and re-import.

Import accepts a ``note`` for both registers, but the export queries
omitted it, so moving a clinic by export/import silently lost every
note. The unmasked export must carry it; the masked export must still
hide it.
"""

from casebridge import csv_import, governance, outreach
from casebridge.store import Store
from tests.conftest import ACTOR


def test_location_note_survives_export_roundtrip(store, tmp_path):
    outreach.add_location(store, ACTOR, name="North Hall", capacity=20, note="Key with caretaker")
    text = csv_import.export_csv_text(store, "locations")
    assert "Key with caretaker" in text
    assert "Key with caretaker" not in csv_import.export_csv_text(store, "locations", masked=True)
    fresh = Store(tmp_path / "fresh-locations.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "locations", text)
    assert result["failed"] == 0, result
    row = fresh.conn.execute("SELECT name, note FROM outreach_locations").fetchone()
    assert tuple(row) == ("North Hall", "Key with caretaker")


def test_board_member_note_survives_export_roundtrip(store, tmp_path):
    governance.add_board_member(
        store, ACTOR, full_name="Mona Adel", appointed_on="2025-01-10", note="Treasurer since 2025"
    )
    text = csv_import.export_csv_text(store, "board_members")
    assert "Treasurer since 2025" in text
    assert "Treasurer since 2025" not in csv_import.export_csv_text(
        store, "board_members", masked=True
    )
    fresh = Store(tmp_path / "fresh-board.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "board_members", text)
    assert result["failed"] == 0, result
    row = fresh.conn.execute("SELECT full_name, note FROM board_members").fetchone()
    assert tuple(row) == ("Mona Adel", "Treasurer since 2025")
