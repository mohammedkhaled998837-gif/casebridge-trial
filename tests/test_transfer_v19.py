"""Schema v19 export/import round trip and pre-v19 bundle import."""

from casebridge import (
    client_transport,
    confidential_waste,
    interpreter_bookings,
    lone_working,
    transfer,
)
from casebridge.store import Store
from tests.conftest import ACTOR, make_person

ROUND18_TABLES = (
    "transport_batches",
    "transport_vouchers",
    "lone_work_sessions",
    "lone_work_checkins",
    "interpreter_agencies",
    "agency_interpreter_bookings",
    "waste_bins",
    "waste_collections",
)


def _seed(clinic):
    store = clinic["store"]
    batch = client_transport.add_batch(
        store,
        ACTOR,
        code="BUS-1",
        mode="bus",
        face_value_cents=250,
        quantity=5,
        purchased_on="2026-12-01",
        expires_on="2027-03-31",
    )
    person = make_person(store)
    client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
        reason="court attendance",
    )
    session = lone_working.plan_session(
        store,
        ACTOR,
        max_session_hours=16,
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        kind="home_visit",
        location_detail="client home",
        starts_at="2026-12-02T09:00:00+00:00",
        expected_back_at="2026-12-02T12:00:00+00:00",
    )
    lone_working.start_session(store, ACTOR, session["id"], at="2026-12-02T09:00:00+00:00")
    agency = interpreter_bookings.add_agency(
        store,
        ACTOR,
        code="LINGUA",
        name="Lingua Agency",
        languages="ar,ur",
        modes="in_person,phone",
        hourly_rate_cents=6_000,
    )
    interpreter_bookings.request_booking(
        store,
        ACTOR,
        max_booking_hours=12,
        agency_id=agency["id"],
        language="ar",
        mode="in_person",
        requested_by_staff_id=clinic["attorney"]["id"],
        person_id=person["id"],
        starts_at="2026-12-05T10:00:00+00:00",
        ends_at="2026-12-05T11:00:00+00:00",
    )
    waste_bin = confidential_waste.add_bin(
        store, ACTOR, code="CW-1", location_detail="office", capacity_litres=120
    )
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=95)
    confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-08"
    )


def test_v19_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND18_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND18_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            client_transport.transport_report(target, as_of="2026-12-04")["totals"]["outstanding"]
            == 1
        )
        assert (
            lone_working.lone_work_report(target, as_of="2026-12-02T10:00:00+00:00")["totals"][
                "active"
            ]
            == 1
        )
        assert (
            interpreter_bookings.agency_report(target, as_of="2026-12-04T09:00:00+00:00")["totals"][
                "requested"
            ]
            == 1
        )
        assert (
            confidential_waste.waste_report(target, as_of="2026-12-09", full_percent=90)["totals"][
                "full_bins"
            ]
            == 1
        )
    finally:
        target.close()


def test_v18_bundle_imports_with_transport_interpreters_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 18
    for table in ROUND18_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND18_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
