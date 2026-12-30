"""An adverse-party name containing ';' must survive CSV round-trip.

The export joins opponents with '; ' and import splits on ';', so a
single opponent whose name itself contains a semicolon used to come
back as two opponents in the fresh clinic.
"""

from casebridge import csv_import, intakes
from casebridge.store import Store
from tests.conftest import ACTOR


def _person(store):
    return intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210000,
    )


def test_adverse_name_with_semicolon_roundtrips_as_one_party(store, tmp_path):
    person = _person(store)
    intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Eviction notice",
        urgency="high",
        received_on="2026-01-05",
        adverse_parties=["Harbor; North Housing", "Harbor Properties"],
    )

    text = csv_import.export_csv_text(store, "intakes")
    masked = csv_import.export_csv_text(store, "intakes", masked=True)

    fresh = Store(tmp_path / "fresh.db")
    _person(fresh)
    result = csv_import.import_csv_text(fresh, ACTOR, "intakes", text)

    # Hand check: one intake, exactly the two opponents named above.
    assert result["imported"] == 1
    assert result["failed"] == 0
    names = [
        r[0]
        for r in fresh.conn.execute("SELECT full_name FROM adverse_parties ORDER BY id").fetchall()
    ]
    assert names == ["Harbor; North Housing", "Harbor Properties"]
    assert "Harbor; North Housing" not in masked
    assert "Harbor Properties" not in masked
