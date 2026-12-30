"""Exports carrying an ``active`` column must re-import faithfully.

Programmes, locations, and board members all export an
``active`` column, exactly like staff. Re-importing such an export
into a fresh clinic must keep inactive records inactive, never
reject the whole file as an unknown column, and never silently
resurrect an inactive record as active.
"""

from casebridge import csv_import, funding, governance, outreach
from casebridge.store import Store
from tests.conftest import ACTOR


def _roundtrip(store, tmp_path, entity, table, name_column):
    text = csv_import.export_csv_text(store, entity)
    fresh = Store(tmp_path / f"fresh-{entity}.db")
    result = csv_import.import_csv_text(fresh, ACTOR, entity, text)
    assert result["failed"] == 0, result
    rows = fresh.conn.execute(
        f"SELECT {name_column}, active FROM {table} ORDER BY {name_column}"  # noqa: S608
    ).fetchall()
    return [(row[0], row[1]) for row in rows]


def test_programme_export_reimports_with_active_flags(store, tmp_path):
    funding.add_programme(store, ACTOR, name="Housing Help")
    gone = funding.add_programme(store, ACTOR, name="Closed Clinic")
    funding.deactivate_programme(store, ACTOR, int(gone["id"]))
    assert _roundtrip(store, tmp_path, "programmes", "programmes", "name") == [
        ("Closed Clinic", 0),
        ("Housing Help", 1),
    ]


def test_location_export_reimports_with_active_flags(store, tmp_path):
    outreach.add_location(store, ACTOR, name="North Hall", capacity=20)
    gone = outreach.add_location(store, ACTOR, name="Shut Centre", capacity=6)
    outreach.deactivate_location(store, ACTOR, int(gone["id"]))
    assert _roundtrip(store, tmp_path, "locations", "outreach_locations", "name") == [
        ("North Hall", 1),
        ("Shut Centre", 0),
    ]


def test_board_member_export_reimports_with_active_flags(store, tmp_path):
    governance.add_board_member(store, ACTOR, full_name="Mona Adel", appointed_on="2025-01-10")
    gone = governance.add_board_member(
        store, ACTOR, full_name="Rami Nasser", appointed_on="2024-03-01"
    )
    governance.retire_board_member(store, ACTOR, int(gone["id"]))
    assert _roundtrip(store, tmp_path, "board_members", "board_members", "full_name") == [
        ("Mona Adel", 1),
        ("Rami Nasser", 0),
    ]


def test_blank_active_cell_is_named_error_not_a_guess(store):
    text = "name,active\nHousing Help,\n"
    result = csv_import.import_csv_text(store, ACTOR, "programmes", text)
    assert result["imported"] == 0
    assert result["failed"] == 1
    assert "active" in str(result["failures"])
