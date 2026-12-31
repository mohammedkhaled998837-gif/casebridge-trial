"""Schema v22 export/import round trip and pre-v22 bundle import."""

from casebridge import cleaning, fire_safety, helpdesk, ppe, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND21_TABLES = (
    "fire_equipment",
    "fire_checks",
    "fire_drills",
    "cleaning_schedules",
    "cleaning_visits",
    "cleaning_issues",
    "helpdesk_tickets",
    "helpdesk_updates",
    "ppe_items",
    "ppe_issues",
)


def _seed(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = fire_safety.add_equipment(store, ACTOR, code="EXT-1", service_due_on="2027-01-01")
    fire_safety.record_check(
        store, ACTOR, item["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-01-05"
    )
    fire_safety.record_drill(
        store,
        ACTOR,
        conducted_by_staff_id=staff,
        held_on="2026-01-05",
        evacuation_seconds=120,
        participants=5,
    )
    schedule = cleaning.add_schedule(store, ACTOR, code="CLN-1", starts_on="2026-01-05", weekday=0)
    visit = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-05")
    cleaning.record_visit_outcome(
        store, ACTOR, visit["id"], outcome="completed", actual_minutes=60, quality="pass"
    )
    cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        schedule_id=schedule["id"],
        detail="bins",
        reported_on="2026-01-06",
    )
    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-1",
        reported_by_staff_id=staff,
        subject="laptop",
        category="hardware",
        priority="normal",
        opened_on="2026-01-05",
        due_on="2026-01-12",
        assignee_staff_id=staff,
    )
    helpdesk.add_update(
        store, ACTOR, ticket["id"], author_staff_id=staff, body="looking", created_on="2026-01-05"
    )
    gloves = ppe.add_item(store, ACTOR, code="GLV-M", stock_quantity=10, reorder_level=2)
    ppe.issue_item(store, ACTOR, gloves["id"], staff_id=staff, quantity=3, issued_on="2026-01-05")


def test_v22_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND21_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND21_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert fire_safety.fire_report(target, as_of="2026-01-06")["totals"]["ready"] == 1
        assert cleaning.cleaning_report(target)["totals"]["completed"] == 1
        assert helpdesk.helpdesk_report(target)["totals"]["open"] == 1
        assert ppe.ppe_report(target)["totals"]["outstanding_units"] == 3
    finally:
        target.close()


def test_v21_bundle_imports_with_fire_cleaning_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 21
    for table in ROUND21_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND21_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
