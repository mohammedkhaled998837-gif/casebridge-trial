"""translation archive edges: attention, CSV privacy, health counts."""

from conftest import CHOICES

from casebridge import (
    access_adjustments,
    archive_boxes,
    attention,
    csv_import,
    observability,
    translation_jobs,
    vehicle_pool,
)
from tests.conftest import ACTOR, make_person


def _seed(clinic):
    store = clinic["store"]
    person = make_person(store)
    translation_jobs.add_job(
        store,
        ACTOR,
        code="TR-1",
        requested_by_staff_id=clinic["attorney"]["id"],
        source_language="en",
        target_language="ar",
        due_on="2026-12-01",
        person_id=person["id"],
        note="SECRET-NOTE",
    )
    box = archive_boxes.add_box(
        store,
        ACTOR,
        code="BOX-1",
        sealed_on="2020-01-15",
        retention_review_on="2026-01-15",
        location_detail="SECRET-VAULT",
    )
    retrieval = archive_boxes.request_retrieval(
        store,
        ACTOR,
        box_id=box["id"],
        requested_by_staff_id=clinic["attorney"]["id"],
        requested_on="2026-11-20",
        due_back_on="2026-12-05",
    )
    archive_boxes.record_retrieval(
        store, ACTOR, retrieval["id"], outcome="received", on="2026-11-22"
    )
    vehicle = vehicle_pool.add_vehicle(
        store, ACTOR, code="VAN-1", registration="SECRET-PLATE", odometer_km=50000
    )
    vehicle_pool.report_defect(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="critical",
        description="SECRET-DEFECT",
        reported_on="2026-12-10",
    )
    adjustment = access_adjustments.add_adjustment(
        store,
        ACTOR,
        kind="document_format",
        detail="SECRET-DETAIL",
        person_id=person["id"],
        requested_on="2026-01-05",
    )
    access_adjustments.decide_adjustment(
        store, ACTOR, adjustment["id"], outcome="agreed", review_on="2026-07-01", on="2026-01-06"
    )
    return box, vehicle


def test_attention_surfaces_translation_archive(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-12-20", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("vehicles", "high") in areas
    assert ("translation", "medium") in areas
    assert ("archive", "medium") in areas
    assert ("adjustments", "medium") in areas
    messages = " ".join(item["message"] for item in report["items"])
    for secret in ("SECRET-NOTE", "SECRET-VAULT", "SECRET-PLATE", "SECRET-DEFECT", "SECRET-DETAIL"):
        assert secret not in messages


def test_csv_exports_exclude_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    for entity, forbidden in (
        ("translation_jobs", ("SECRET-NOTE", "note", "cancel_reason")),
        ("archive_boxes", ("SECRET-VAULT", "location_detail", "destruction_ref")),
        ("pool_vehicles", ("SECRET-PLATE", "registration")),
        ("vehicle_defects", ("SECRET-DEFECT", "description", "resolution_note")),
        ("access_adjustments", ("SECRET-DETAIL", "detail")),
        ("adjustment_reviews", ("note",)),
    ):
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (entity, needle)


def test_health_counts_translation_archive(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 46
    assert health["translation_open_jobs"] == 1
    assert health["archive_boxes_retrieved"] == 1
    assert health["archive_overdue_returns"] == 1
    assert health["vehicles_open_critical_defects"] == 1
    assert health["vehicles_bookable"] == 0
    assert health["adjustments_review_overdue"] == 1
    assert health["counts"]["translation_jobs"] == 1
    assert health["counts"]["pool_vehicles"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_vehicles_open_critical_defects 1" in metrics
    assert "casebridge_translation_open_jobs 1" in metrics
