"""transport interpreters edges: attention, CSV privacy, health counts."""

from conftest import CHOICES

from casebridge import (
    attention,
    client_transport,
    confidential_waste,
    csv_import,
    interpreter_bookings,
    lone_working,
    observability,
)
from tests.conftest import ACTOR, make_person


def _seed(clinic):
    store = clinic["store"]
    batch = client_transport.add_batch(
        store,
        ACTOR,
        code="BUS-1",
        mode="bus",
        face_value_cents=250,
        quantity=2,
        purchased_on="2026-11-01",
        expires_on="2026-12-01",
    )
    person = make_person(store)
    client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-11-02",
        reason="SECRET-REASON",
    )
    lone_working.plan_session(
        store,
        ACTOR,
        max_session_hours=16,
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        kind="home_visit",
        location_detail="SECRET-ADDRESS",
        starts_at="2026-12-19T09:00:00+00:00",
        expected_back_at="2026-12-19T12:00:00+00:00",
    )
    agency = interpreter_bookings.add_agency(
        store,
        ACTOR,
        code="LINGUA",
        name="Lingua Agency",
        languages="ar,ur",
        modes="in_person,phone",
        contact="SECRET-CONTACT",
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
        starts_at="2026-12-21T10:00:00+00:00",
        ends_at="2026-12-21T11:00:00+00:00",
    )
    waste_bin = confidential_waste.add_bin(
        store, ACTOR, code="CW-1", location_detail="SECRET-CUPBOARD", capacity_litres=120
    )
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=100)
    return batch, waste_bin


def test_attention_surfaces_transport_interpreters(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-12-20", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("lone_working", "high") in areas
    assert ("agency_interpreters", "high") in areas
    assert ("transport", "medium") in areas
    assert ("confidential_waste", "medium") in areas
    messages = " ".join(item["message"] for item in report["items"])
    for secret in ("SECRET-REASON", "SECRET-ADDRESS", "SECRET-CONTACT", "SECRET-CUPBOARD"):
        assert secret not in messages


def test_csv_exports_exclude_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    for entity, forbidden in (
        ("transport_vouchers", ("SECRET-REASON", "reason")),
        ("lone_work_sessions", ("SECRET-ADDRESS", "location_detail")),
        ("interpreter_agencies", ("SECRET-CONTACT", "contact")),
        ("agency_interpreter_bookings", ("interpreter_name", "confirmation_ref")),
        ("waste_bins", ("SECRET-CUPBOARD", "location_detail")),
        ("waste_collections", ("certificate_ref",)),
    ):
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (entity, needle)


def test_health_counts_transport_interpreters(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 51
    assert health["transport_outstanding_vouchers"] == 1
    assert health["transport_outstanding_value_cents"] == 250
    assert health["waste_full_bins"] == 1
    assert health["waste_bins_needing_collection"] == 1
    assert health["counts"]["transport_vouchers"] == 1
    assert health["counts"]["waste_bins"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_waste_bins_needing_collection 1" in metrics
    assert "casebridge_transport_outstanding_vouchers 1" in metrics
