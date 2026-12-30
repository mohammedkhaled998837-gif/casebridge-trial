"""Schema v17 export/import round trip and pre-v17 bundle import."""

from casebridge import appraisals, premises, rooms, site_keys, transfer, travel
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND16_TABLES = (
    "rooms",
    "room_bookings",
    "appraisal_cycles",
    "appraisals",
    "appraisal_objectives",
    "travel_claims",
    "site_keys",
    "key_issues",
)


def _seed(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Main office")
    room = rooms.add_room(
        store,
        ACTOR,
        premises_id=site["id"],
        code="R1",
        name="Interview 1",
        capacity=3,
        confidential=True,
    )
    rooms.book_room(
        store,
        ACTOR,
        room_id=room["id"],
        title="Client meeting",
        starts_at="2027-01-10T10:00:00+00:00",
        ends_at="2027-01-10T11:00:00+00:00",
        booked_by_staff_id=clinic["attorney"]["id"],
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    cycle = appraisals.add_cycle(
        store,
        ACTOR,
        code="FY26",
        title="FY26",
        period_start="2025-04-01",
        period_end="2026-03-31",
        due_on="2026-04-30",
    )
    appraisal = appraisals.schedule_appraisal(
        store,
        ACTOR,
        cycle_id=cycle["id"],
        staff_id=clinic["attorney"]["id"],
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    appraisals.add_objective(
        store, ACTOR, appraisal_id=appraisal["id"], title="Clear backlog", weight_pct=100
    )
    travel.add_claim(
        store,
        ACTOR,
        reference="TRV-1",
        staff_id=clinic["attorney"]["id"],
        purpose="Court cover",
        travelled_on="2026-12-01",
        distance_km=40,
        rate_cents_per_km=45,
    )
    key = site_keys.add_key(store, ACTOR, code="K1", label="Front door", premises_id=site["id"])
    site_keys.issue_key(
        store, ACTOR, key_id=key["id"], staff_id=clinic["attorney"]["id"], issued_on="2026-12-01"
    )


def test_v17_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND16_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND16_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert rooms.rooms_report(target, as_of="2027-01-15")["totals"]["rooms"] == 1
        assert (
            travel.travel_report(
                target, as_of="2026-12-25", decision_target_days=14, payment_target_days=30
            )["totals"]["claims"]
            == 1
        )
        assert site_keys.keys_report(target, as_of="2026-12-25")["totals"]["issued"] == 1
        assert appraisals.appraisals_report(target, as_of="2026-05-01")["totals"]["cycles"] == 1
    finally:
        target.close()


def test_v16_bundle_imports_with_rooms_appraisals_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 16
    for table in ROUND16_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND16_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
