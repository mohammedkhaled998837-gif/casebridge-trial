"""An intake export must re-import without losing adverse parties,
and a screened/decided intake must never silently reset to new."""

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


def test_intake_export_reimports_with_adverse_parties(store, tmp_path):
    person = _person(store)
    intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Eviction notice",
        urgency="high",
        received_on="2026-01-05",
        adverse_parties=["Harbor Housing", "Harbor Properties"],
    )

    text = csv_import.export_csv_text(store, "intakes")
    masked = csv_import.export_csv_text(store, "intakes", masked=True)

    fresh = Store(tmp_path / "fresh.db")
    _person(fresh)
    result = csv_import.import_csv_text(fresh, ACTOR, "intakes", text)

    # Hand check: one new intake with exactly two named opponents.
    assert result["imported"] == 1
    assert result["failed"] == 0
    row = fresh.conn.execute("SELECT status, urgency FROM intakes").fetchone()
    assert (row[0], row[1]) == ("new", "high")
    names = [
        r[0]
        for r in fresh.conn.execute(
            "SELECT full_name FROM adverse_parties ORDER BY full_name"
        ).fetchall()
    ]
    assert names == ["Harbor Housing", "Harbor Properties"]
    assert "Harbor Housing" not in masked
    assert "Harbor Properties" not in masked


def test_non_new_status_row_fails_named_and_new_row_imports(store):
    _person(store)
    text = (
        "person_id,issue_area,summary,received_on,urgency,status,adverse_parties\n"
        "1,housing,Decided already,2026-01-05,normal,accepted,Harbor Housing\n"
        "1,housing,Fresh request,2026-01-06,normal,new,Harbor Housing\n"
        "1,housing,Blank status,2026-01-07,normal,,Harbor Housing\n"
        "1,housing,Unknown status,2026-01-08,normal,bogus,Harbor Housing\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "intakes", text)

    # Hand check: only the new row may enter; the other three fail
    # naming status, never resetting a decision to new.
    assert result["imported"] == 1
    assert result["failed"] == 3
    assert all("status" in failure["message"] for failure in result["failures"])
    summaries = [
        r[0] for r in store.conn.execute("SELECT summary FROM intakes ORDER BY id").fetchall()
    ]
    assert summaries == ["Fresh request"]
