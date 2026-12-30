"""Schema v23 export/import round trip and pre-v23 bundle import."""

from casebridge import library, parking, pat_testing, reminders, scheduling, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter

ROUND22_TABLES = (
    "pat_appliances",
    "pat_tests",
    "appointment_reminders",
    "reminder_attempts",
    "parking_bays",
    "parking_permits",
    "library_items",
    "library_loans",
)


def _seed(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    appliance = pat_testing.add_appliance(store, ACTOR, code="KET-1", kind="kettle")
    pat_testing.record_test(
        store,
        ACTOR,
        appliance["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-05",
    )
    person, _intake, matter = make_matter(clinic)
    appointment = scheduling.book_appointment(
        store,
        ACTOR,
        person_id=person["id"],
        staff_id=staff,
        starts_at="2026-01-12T10:00+00:00",
        ends_at="2026-01-12T11:00+00:00",
        purpose="review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )
    reminder = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on="2026-01-10",
        channel="sms",
        language="en",
        consent_basis="explicit",
        contact_detail="secret number",
    )
    reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="delivered",
        attempted_on="2026-01-10",
        max_attempts=3,
    )
    bay = parking.add_bay(store, ACTOR, code="B1", kind="accessible")
    parking.add_permit(
        store, ACTOR, bay["id"], starts_on="2026-01-05", ends_on="2026-01-31", staff_id=staff
    )
    item = library.add_item(store, ACTOR, code="BK-1", title="Housing guide", copies_total=2)
    library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on="2026-01-05")


def test_v23_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND22_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND22_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert pat_testing.pat_report(target, as_of="2026-01-06")["totals"]["ready"] == 1
        assert reminders.reminders_report(target)["totals"]["sent"] == 1
        assert parking.parking_report(target, as_of="2026-01-10")["totals"]["live_permits"] == 1
        assert library.library_report(target)["totals"]["outstanding_loans"] == 1
    finally:
        target.close()


def test_v22_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 22
    for table in ROUND22_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v22.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert pat_testing.pat_report(target)["totals"]["appliances"] == 0
        assert library.library_report(target)["totals"]["items"] == 0
    finally:
        target.close()
