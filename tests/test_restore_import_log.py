"""Restore must not carry the applied-file marker past the data.

A file imported after a backup is gone again after restoring that
backup, so importing the same file must work. A file imported
before the backup is still in the restored data, so importing it
again must still be refused as already applied.
"""

import json

import pytest

from casebridge import csv_import, intakes, transfer
from casebridge.errors import ValidationError
from casebridge.screen import Screen
from casebridge.store import Store

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"
CHOICES = {
    "eligibility_base_cents": 180000,
    "eligibility_per_person_cents": 65000,
    "eligibility_borderline_percent": 125,
    "staff_capacity": 20,
    "receipt_threshold_cents": 2500,
    "supervisor_threshold_cents": 50000,
    "small_cell_threshold": 5,
    "attention_within_days": 14,
}
BEFORE = HEADER + "Mona Khalil,ar,3,210000,mona@x.org\n"
AFTER = HEADER + "Omar Adel,ar,2,150000,omar@x.org\n"


def test_restore_rolls_back_applied_file_marker_with_data(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps(CHOICES))
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    t = {"token": screen.token}
    assert csv_import.import_csv_text(screen.store, "coord", "persons", BEFORE)["imported"] == 1
    screen.handle("/backup", t)
    assert csv_import.import_csv_text(screen.store, "coord", "persons", AFTER)["imported"] == 1
    screen.handle("/restore", {**t, "confirm": "yes"})
    names = [p["full_name"] for p in intakes.list_persons(screen.store)]
    assert names == ["Mona Khalil"]
    # The after-backup file's data was rolled back: it applies again.
    assert csv_import.import_csv_text(screen.store, "coord", "persons", AFTER)["imported"] == 1
    # The before-backup file is in the restored data: still refused.
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(screen.store, "coord", "persons", BEFORE)
    screen.store.close()


def test_pre_marker_restored_db_gets_empty_marker_table(tmp_path):
    """A database restored before the marker table existed must open.

    The preserved audit history may describe rolled-back imports, so
    no backfill; but the empty table itself must exist or every
    import and backup crashes with no such table.
    """
    path = tmp_path / "old.db"
    store = Store(path)
    store.conn.execute("DROP TABLE applied_import_files")
    store.conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at)"
        " VALUES ('coord', 'restore.preserve', 'backup', 0, 'backup=old',"
        " '2026-01-01T00:00:00+00:00')"
    )
    store.close()
    reopened = Store(path)
    assert csv_import.import_csv_text(reopened, "coord", "persons", BEFORE)["imported"] == 1
    bundle = transfer.export_bundle(reopened)
    assert len(bundle["tables"]["persons"]) == 1
    assert len(bundle["tables"]["applied_import_files"]) == 1
    reopened.close()


def test_opening_second_store_during_write_takes_no_write_lock(tmp_path):
    """Opening a database with nothing to backfill is a read.

    While one connection holds the write lock, a second opener must
    still open and read; only its own write is refused, with the
    named locked error instead of a raw sqlite failure at open.
    """
    path = tmp_path / "clinic.db"
    store = Store(path)
    store.conn.execute("BEGIN IMMEDIATE")
    try:
        other = Store(path, busy_timeout_ms=0)
        try:
            assert intakes.list_persons(other) == []
            with pytest.raises(ValidationError, match="locked"):
                intakes.add_person(
                    other,
                    "coord",
                    full_name="Late Person",
                    language="en",
                    household_size=1,
                    monthly_income_cents=0,
                )
        finally:
            other.close()
    finally:
        store.conn.execute("ROLLBACK")
        store.close()
