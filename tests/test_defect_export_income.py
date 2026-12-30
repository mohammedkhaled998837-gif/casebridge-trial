"""Defects slice 1: cross-part mismatches found by hand, not new choices."""

from casebridge import csv_import, intakes
from tests.conftest import ACTOR


def test_persons_export_reimports_same_income_not_times_100(clinic):
    store = clinic["store"]
    intakes.add_person(
        store,
        ACTOR,
        full_name="Mona Ali",
        language="ar",
        household_size=3,
        monthly_income_cents=210_000,
        contact="mona@example.org",
    )
    text = csv_import.export_csv_text(store, "persons")
    # Hand check: 2100.00 whole units stored as 210000 minor; the file
    # a user re-imports must say the same 2100, not 210000 (=210000.00).
    assert "2100.00" in text
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 0  # duplicate, not a second richer Mona
    rows = store.conn.execute("SELECT monthly_income_cents FROM persons").fetchall()
    assert [r[0] for r in rows] == [210_000]
