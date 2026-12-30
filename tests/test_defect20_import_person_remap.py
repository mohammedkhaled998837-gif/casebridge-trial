"""An intakes file from another clinic must not attach to whoever
holds that person_id here.

person_id is a number inside the exporting clinic only. The export
therefore carries the person's name and contact, and import remaps
to the matching person in this clinic -- or refuses the row when
there is no match or the name is ambiguous. An old export without
the name is refused rather than trusted.
"""

from casebridge import csv_import, intakes
from casebridge.store import Store
from tests.conftest import ACTOR


def _person(store, name, contact=""):
    return intakes.add_person(
        store,
        ACTOR,
        full_name=name,
        language="en",
        household_size=2,
        monthly_income_cents=150000,
        contact=contact,
    )


def _source_export(store):
    alice = _person(store, "Alice Haddad", "alice@example.org")
    intakes.add_intake(
        store,
        ACTOR,
        person_id=alice["id"],
        issue_area="housing",
        summary="Eviction notice",
        urgency="high",
        received_on="2026-01-05",
        adverse_parties=["Harbor Housing"],
    )
    return (
        csv_import.export_csv_text(store, "persons"),
        csv_import.export_csv_text(store, "intakes"),
    )


def _intake_person_ids(store):
    return [r[0] for r in store.conn.execute("SELECT person_id FROM intakes").fetchall()]


def test_export_remaps_to_same_person_under_a_different_id(store, tmp_path):
    persons_text, intakes_text = _source_export(store)
    assert "Alice Haddad" in intakes_text

    target = Store(tmp_path / "target.db")
    bob = _person(target, "Bob Nasser", "bob@example.org")
    assert bob["id"] == 1  # the id Alice held in the source clinic
    csv_import.import_csv_text(target, ACTOR, "persons", persons_text)
    alice_here = target.conn.execute(
        "SELECT id FROM persons WHERE full_name = 'Alice Haddad'"
    ).fetchone()[0]
    assert alice_here == 2

    result = csv_import.import_csv_text(target, ACTOR, "intakes", intakes_text)

    # Hand check: the intake follows Alice to her new id 2; Bob,
    # who happens to hold her old id 1 here, gets nothing.
    assert result["imported"] == 1
    assert result["failed"] == 0
    assert _intake_person_ids(target) == [2]


def test_export_refused_when_person_not_in_this_clinic(store, tmp_path):
    _persons_text, intakes_text = _source_export(store)

    target = Store(tmp_path / "target.db")
    _person(target, "Bob Nasser", "bob@example.org")
    result = csv_import.import_csv_text(target, ACTOR, "intakes", intakes_text)

    # Hand check: Alice was never imported here, so the row fails
    # naming person_name instead of landing on Bob (id 1).
    assert result["imported"] == 0
    assert result["failed"] == 1
    assert "person_name" in result["failures"][0]["message"]
    assert _intake_person_ids(target) == []


def test_old_export_without_person_name_is_refused(store):
    _person(store, "Bob Nasser", "bob@example.org")
    old_export = (
        "id,person_id,issue_area,urgency,status,received_on,summary,adverse_parties\n"
        "1,1,housing,high,new,2026-01-05,Eviction notice,Harbor Housing\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "intakes", old_export)

    # Hand check: person_id 1 meant Alice in the exporting clinic;
    # with no name to remap by, nothing attaches to Bob here.
    assert result["imported"] == 0
    assert result["failed"] == 1
    assert "person_name" in result["failures"][0]["message"]
    assert _intake_person_ids(store) == []


def test_ambiguous_name_refused_until_contact_tells_them_apart(store):
    first = _person(store, "Sam Lee", "sam.one@example.org")
    second = _person(store, "Sam Lee", "sam.two@example.org")
    header = (
        "person_id,person_name,person_contact,issue_area,summary,"
        "received_on,urgency,adverse_parties\n"
    )
    ambiguous = header + "1,Sam Lee,,housing,Eviction notice,2026-01-05,high,\n"
    result = csv_import.import_csv_text(store, ACTOR, "intakes", ambiguous)
    assert result["imported"] == 0
    assert result["failed"] == 1
    assert "person_contact" in result["failures"][0]["message"]
    assert _intake_person_ids(store) == []

    # The contact names the second Sam Lee; the file's person_id
    # (the first Sam's id here) must not override that.
    told_apart = header + "1,Sam Lee,sam.two@example.org,housing,Eviction notice,2026-01-05,high,\n"
    result = csv_import.import_csv_text(store, ACTOR, "intakes", told_apart)
    assert result["imported"] == 1
    assert result["failed"] == 0
    assert _intake_person_ids(store) == [second["id"]]
    assert first["id"] != second["id"]
