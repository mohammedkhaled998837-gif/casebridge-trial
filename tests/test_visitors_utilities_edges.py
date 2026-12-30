"""visitors utilities edges: attention, CSV privacy, health counts."""

from conftest import CHOICES

from casebridge import (
    attention,
    csv_import,
    first_aid,
    observability,
    post_room,
    utilities,
    visitor_log,
)
from tests.conftest import ACTOR


def _seed(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    visitor_log.sign_in(
        store,
        ACTOR,
        host_staff_id=staff,
        visitor_name="SECRET-VISITOR",
        organisation="SECRET-ORG",
        badge_code="B1",
        signed_in_at="2026-12-20T09:00:00+00:00",
        expected_out_at="2026-12-20T10:00:00+00:00",
        note="SECRET-NOTE",
    )
    dispatch = post_room.prepare_dispatch(
        store,
        ACTOR,
        code="M1",
        prepared_by_staff_id=staff,
        service="courier",
        expected_delivery_on="2026-12-05",
        note="SECRET-NOTE",
    )
    post_room.send_dispatch(
        store,
        ACTOR,
        dispatch["id"],
        sent_by_staff_id=staff,
        on="2026-12-02",
        tracking_ref="SECRET-TRACK",
        proof_ref="SECRET-PROOF",
    )
    kit = first_aid.add_equipment(store, ACTOR, code="KIT-1", location_detail="SECRET-CUPBOARD")
    first_aid.record_check(
        store,
        ACTOR,
        kit["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-12-01",
        missing_items="SECRET-MISSING",
    )
    meter = utilities.add_meter(store, ACTOR, code="ELEC-1", meter_serial="SECRET-SERIAL")
    utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start="2026-11-01",
        period_end="2026-11-30",
        billed_units=200,
        billed_cost_cents=7000,
        due_on="2026-12-15",
        note="SECRET-NOTE",
    )


def test_attention_surfaces_visitors_utilities(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-12-21", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("first_aid", "high") in areas
    assert ("visitors", "medium") in areas
    assert ("post", "medium") in areas
    assert ("utilities", "medium") in areas
    messages = " ".join(item["message"] for item in report["items"])
    for secret in (
        "SECRET-VISITOR",
        "SECRET-ORG",
        "SECRET-NOTE",
        "SECRET-TRACK",
        "SECRET-PROOF",
        "SECRET-CUPBOARD",
        "SECRET-MISSING",
        "SECRET-SERIAL",
    ):
        assert secret not in messages


def test_csv_exports_exclude_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    for entity, forbidden in (
        ("visitor_visits", ("SECRET-VISITOR", "SECRET-ORG", "visitor_name", "organisation")),
        ("mail_dispatches", ("SECRET-TRACK", "SECRET-PROOF", "tracking_ref", "proof_ref")),
        ("first_aid_equipment", ("SECRET-CUPBOARD", "location_detail")),
        ("first_aid_checks", ("SECRET-MISSING", "missing_items")),
        ("utility_meters", ("SECRET-SERIAL", "meter_serial")),
        ("utility_bills", ("SECRET-NOTE", "note")),
    ):
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (entity, needle)


def test_health_counts_visitors_utilities(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 44
    assert health["visitors_on_site"] == 1
    assert health["mail_delivery_overdue"] == 1
    assert health["first_aid_out_of_service"] == 1
    assert health["utility_overdue_bills"] == 1
    assert health["utility_active_meters"] == 1
    assert health["counts"]["visitor_visits"] == 1
    assert health["counts"]["utility_bills"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_first_aid_out_of_service 1" in metrics
    assert "casebridge_visitors_on_site 1" in metrics
