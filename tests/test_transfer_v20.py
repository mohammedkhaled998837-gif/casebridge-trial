"""Schema v20 export/import round trip and pre-v20 bundle import."""

from casebridge import access_adjustments, archive_boxes, transfer, translation_jobs, vehicle_pool
from casebridge.store import Store
from tests.conftest import ACTOR, make_person

ROUND19_TABLES = (
    "translation_jobs",
    "archive_boxes",
    "archive_retrievals",
    "pool_vehicles",
    "vehicle_bookings",
    "vehicle_defects",
    "access_adjustments",
    "adjustment_reviews",
)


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
        due_on="2026-12-10",
        person_id=person["id"],
    )
    box = archive_boxes.add_box(
        store,
        ACTOR,
        code="BOX-1",
        sealed_on="2020-01-15",
        retention_review_on="2026-01-15",
        file_count=40,
    )
    archive_boxes.request_retrieval(
        store,
        ACTOR,
        box_id=box["id"],
        requested_by_staff_id=clinic["attorney"]["id"],
        requested_on="2026-12-01",
        due_back_on="2026-12-15",
    )
    vehicle = vehicle_pool.add_vehicle(store, ACTOR, code="VAN-1", odometer_km=50000)
    vehicle_pool.book_vehicle(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        driver_staff_id=clinic["attorney"]["id"],
        starts_at="2026-12-05T09:00:00+00:00",
        ends_at="2026-12-05T12:00:00+00:00",
    )
    vehicle_pool.report_defect(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="minor",
        description="mirror loose",
        reported_on="2026-12-04",
    )
    adjustment = access_adjustments.add_adjustment(
        store,
        ACTOR,
        kind="document_format",
        detail="large print",
        person_id=person["id"],
        requested_on="2026-12-01",
    )
    access_adjustments.decide_adjustment(
        store, ACTOR, adjustment["id"], outcome="agreed", review_on="2027-06-01", on="2026-12-02"
    )
    access_adjustments.review_adjustment(
        store,
        ACTOR,
        adjustment["id"],
        reviewed_by_staff_id=clinic["supervisor"]["id"],
        outcome="continue",
        next_review_on="2027-12-01",
        on="2027-05-20",
    )


def test_v20_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND19_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND19_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            translation_jobs.translation_report(target, as_of="2026-12-05")["totals"]["open"] == 1
        )
        assert archive_boxes.archive_report(target, as_of="2026-12-05")["totals"]["boxes"] == 1
        assert vehicle_pool.vehicle_report(target, as_of="2026-12-05")["totals"]["vehicles"] == 1
        assert (
            access_adjustments.adjustments_report(target, as_of="2027-05-21")["totals"]["agreed"]
            == 1
        )
    finally:
        target.close()


def test_v19_bundle_imports_with_translation_archive_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 19
    for table in ROUND19_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND19_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
