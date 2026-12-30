"""fire cleaning edges: attention, CSV privacy, health counts."""

from datetime import date, timedelta

from conftest import CHOICES

from casebridge import attention, cleaning, csv_import, fire_safety, helpdesk, observability, ppe
from tests.conftest import ACTOR


def _seed(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = fire_safety.add_equipment(
        store, ACTOR, code="EXT-1", location_detail="SECRET-CUPBOARD", service_due_on="2020-01-01"
    )
    fire_safety.record_check(
        store,
        ACTOR,
        item["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2020-01-02",
        fault_detail="SECRET-FAULT",
    )
    fire_safety.record_drill(
        store,
        ACTOR,
        conducted_by_staff_id=staff,
        held_on="2020-01-03",
        outcome="issues_found",
        issues="SECRET-ISSUE",
        follow_up_due_on="2020-01-10",
    )
    schedule = cleaning.add_schedule(
        store, ACTOR, code="CLN-1", starts_on="2020-01-06", weekday=0, areas="SECRET-AREAS"
    )
    cleaning.schedule_visit(
        store, ACTOR, schedule["id"], scheduled_on="2020-01-06", cleaner_name="SECRET-CLEANER"
    )
    cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        schedule_id=schedule["id"],
        detail="SECRET-DIRTY",
        severity="high",
        reported_on="2020-01-07",
    )
    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-1",
        reported_by_staff_id=staff,
        subject="SECRET-SUBJECT",
        detail="SECRET-DETAIL",
        category="hardware",
        priority="critical",
        opened_on="2020-01-01",
        due_on="2020-01-03",
    )
    helpdesk.add_update(
        store,
        ACTOR,
        ticket["id"],
        author_staff_id=staff,
        body="SECRET-BODY",
        created_on="2020-01-01",
    )
    gloves = ppe.add_item(
        store,
        ACTOR,
        code="GLV-M",
        stock_quantity=1,
        reorder_level=1,
        expiry_on="2020-01-01",
        location_detail="SECRET-SHELF",
    )
    return gloves


def test_attention_surfaces_fire_cleaning(clinic):
    _seed(clinic)
    report = attention.attention_report(
        clinic["store"], as_of=date.today().isoformat(), choices=CHOICES
    )
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("fire", "high") in areas
    assert ("cleaning", "medium") in areas
    assert ("helpdesk", "high") in areas
    assert ("ppe", "high") in areas
    messages = " ".join(item["message"] for item in report["items"])
    for secret in (
        "SECRET-CUPBOARD",
        "SECRET-FAULT",
        "SECRET-ISSUE",
        "SECRET-AREAS",
        "SECRET-CLEANER",
        "SECRET-DIRTY",
        "SECRET-SUBJECT",
        "SECRET-DETAIL",
        "SECRET-BODY",
        "SECRET-SHELF",
    ):
        assert secret not in messages


def test_csv_exports_exclude_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    for entity, forbidden in (
        ("fire_equipment", ("SECRET-CUPBOARD", "location_detail")),
        ("fire_checks", ("SECRET-FAULT", "fault_detail")),
        ("fire_drills", ("SECRET-ISSUE", ",issues,")),
        ("cleaning_schedules", ("SECRET-AREAS", "areas")),
        ("cleaning_visits", ("SECRET-CLEANER", "cleaner_name")),
        ("cleaning_issues", ("SECRET-DIRTY", "detail")),
        ("helpdesk_tickets", ("SECRET-SUBJECT", "subject", "SECRET-DETAIL")),
        ("helpdesk_updates", ("SECRET-BODY", "body")),
        ("ppe_items", ("SECRET-SHELF", "location_detail")),
    ):
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (entity, needle)


def test_health_counts_fire_cleaning(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 46
    assert health["fire_out_of_service"] == 1
    assert health["fire_open_drills"] == 1
    assert health["cleaning_overdue_visits"] == 1
    assert health["cleaning_open_issues"] == 1
    assert health["helpdesk_overdue_tickets"] == 1
    assert health["helpdesk_unassigned_tickets"] == 1
    assert health["ppe_expired_items"] == 1
    assert health["ppe_below_reorder"] == 1
    assert health["counts"]["helpdesk_tickets"] == 1
    assert health["counts"]["ppe_items"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_fire_out_of_service 1" in metrics
    assert "casebridge_helpdesk_overdue_tickets 1" in metrics
    assert (date.today() + timedelta(days=1)).isoformat()  # sanity: real dates used above
