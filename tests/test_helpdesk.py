"""Helpdesk tickets, lifecycle, updates and SLA report."""

import pytest

from casebridge import helpdesk
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_ticket_sla_and_lifecycle(clinic):
    store = clinic["store"]
    reporter, assignee = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="hd-1",
        reported_by_staff_id=reporter,
        subject="secret subject",
        detail="secret detail",
        category="hardware",
        priority="high",
        opened_on="2026-01-05",
        due_on="2026-01-09",
    )
    assert ticket["code"] == "HD-1" and ticket["due_on"] == "2026-01-09"  # clinic-chosen, exact
    assert ticket["status"] == "open"
    with pytest.raises(RuleError):
        helpdesk.add_ticket(
            store,
            ACTOR,
            code="HD-1",
            reported_by_staff_id=reporter,
            subject="dup",
            category="hardware",
            priority="high",
            opened_on="2026-01-05",
            due_on="2026-01-09",
        )
    with pytest.raises(RuleError):  # unassigned cannot resolve
        helpdesk.set_ticket_status(
            store, ACTOR, ticket["id"], status="resolved", resolution="fixed", on="2026-01-06"
        )
    assigned = helpdesk.assign_ticket(store, ACTOR, ticket["id"], assignee_staff_id=assignee)
    assert assigned["status"] == "in_progress"
    helpdesk.set_ticket_status(store, ACTOR, ticket["id"], status="waiting", on="2026-01-06")
    with pytest.raises(ValidationError):
        helpdesk.set_ticket_status(store, ACTOR, ticket["id"], status="resolved", on="2026-01-06")
    resolved = helpdesk.set_ticket_status(
        store, ACTOR, ticket["id"], status="resolved", resolution="fixed detail", on="2026-01-07"
    )
    assert resolved["resolved_on"] == "2026-01-07"
    reopened = helpdesk.set_ticket_status(
        store, ACTOR, ticket["id"], status="open", on="2026-01-08"
    )
    assert reopened["resolved_on"] is None and reopened["resolution"] == ""
    helpdesk.set_ticket_status(
        store, ACTOR, ticket["id"], status="resolved", resolution="fixed again", on="2026-01-09"
    )
    closed = helpdesk.set_ticket_status(
        store, ACTOR, ticket["id"], status="closed", on="2026-01-10"
    )
    assert closed["closed_on"] == "2026-01-10"
    with pytest.raises(StateError):
        helpdesk.set_ticket_status(store, ACTOR, ticket["id"], status="open")
    with pytest.raises(StateError):
        helpdesk.add_update(store, ACTOR, ticket["id"], author_staff_id=assignee, body="late")


def test_escalation_updates_and_report(clinic):
    store = clinic["store"]
    reporter, assignee = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-2",
        reported_by_staff_id=reporter,
        subject="printer subject",
        category="printing",
        priority="low",
        opened_on="2026-01-01",
        due_on="2026-01-20",
        assignee_staff_id=assignee,
    )
    assert ticket["due_on"] == "2026-01-20" and ticket["status"] == "in_progress"
    with pytest.raises(ValidationError):
        helpdesk.escalate_ticket(
            store, ACTOR, ticket["id"], priority="low", on="2026-01-02", due_on="2026-01-10"
        )
    with pytest.raises(ValidationError):  # escalation never loosens the clinic's date
        helpdesk.escalate_ticket(
            store, ACTOR, ticket["id"], priority="critical", on="2026-01-05", due_on="2026-01-21"
        )
    escalated = helpdesk.escalate_ticket(
        store, ACTOR, ticket["id"], priority="critical", on="2026-01-05", due_on="2026-01-06"
    )
    assert escalated["due_on"] == "2026-01-06"  # the clinic's tightened date, exact
    update = helpdesk.add_update(
        store,
        ACTOR,
        ticket["id"],
        author_staff_id=assignee,
        body="secret update body",
        kind="work_note",
        created_on="2026-01-05",
    )
    assert update["kind"] == "work_note"
    assert helpdesk.list_updates(store, ticket_id=ticket["id"])[0]["id"] == update["id"]
    assert "secret update" not in str(helpdesk.list_updates(store, ticket_id=ticket["id"]))
    helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-3",
        reported_by_staff_id=reporter,
        subject="other subject",
        category="software",
        priority="normal",
        opened_on="2026-01-01",
        due_on="2026-01-06",
    )
    report = helpdesk.helpdesk_report(store, as_of="2026-01-08")
    assert report["totals"]["open"] == 2
    assert report["totals"]["overdue"] == 2  # both due 2026-01-06
    assert report["totals"]["unassigned"] == 1
    assert "printer subject" not in str(report)
    cancelled = helpdesk.set_ticket_status(
        store,
        ACTOR,
        ticket["id"],
        status="cancelled",
        resolution="duplicate detail",
        on="2026-01-08",
    )
    assert cancelled["status"] == "cancelled"
    assert helpdesk.list_tickets(store, priority="normal")[0]["code"] == "HD-3"


def test_category_priority_and_due_date_are_clinic_choices_never_invented(clinic):
    store = clinic["store"]
    reporter = clinic["attorney"]["id"]
    with pytest.raises(TypeError):
        helpdesk.add_ticket(
            store, ACTOR, code="HD-9", reported_by_staff_id=reporter, subject="printer"
        )
    with pytest.raises(TypeError):
        helpdesk.add_ticket(
            store,
            ACTOR,
            code="HD-9",
            reported_by_staff_id=reporter,
            subject="printer",
            category="printing",
            priority="high",
            opened_on="2026-01-05",
        )
    assert store.conn.execute("SELECT COUNT(*) AS n FROM helpdesk_tickets").fetchone()["n"] == 0
    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-9",
        reported_by_staff_id=reporter,
        subject="printer",
        category="printing",
        priority="high",
        opened_on="2026-01-05",
        due_on="2026-01-12",
    )
    assert ticket["category"] == "printing" and ticket["due_on"] == "2026-01-12"
    with pytest.raises(TypeError):
        helpdesk.escalate_ticket(store, ACTOR, ticket["id"], priority="critical", on="2026-01-06")
