"""Defect 4: a staff export must re-import into a fresh clinic."""

from casebridge import csv_import, intakes
from casebridge.store import Store
from tests.conftest import ACTOR


def test_staff_export_reimports_with_active_flags(store, tmp_path):
    sara = intakes.add_staff(
        store, ACTOR, name="Sara Adel", role="paralegal", languages="ar,en", capacity=12
    )
    omar = intakes.add_staff(
        store, ACTOR, name="Omar Nasser", role="attorney", languages="ar", capacity=8
    )
    intakes.deactivate_staff(store, ACTOR, int(omar["id"]))
    text = csv_import.export_csv_text(store, "staff")

    fresh = Store(tmp_path / "fresh.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "staff", text)
    assert result["imported"] == 2
    assert result["failed"] == 0
    rows = fresh.conn.execute("SELECT name, capacity, active FROM staff ORDER BY name").fetchall()
    # Hand check: Sara stays active (1), Omar stays inactive (0); the
    # export's own active column must not reject the whole file, and
    # must not silently resurrect Omar as active.
    assert [(r[0], r[1], r[2]) for r in rows] == [("Omar Nasser", 8, 0), ("Sara Adel", 12, 1)]
    assert sara["id"] != omar["id"]
