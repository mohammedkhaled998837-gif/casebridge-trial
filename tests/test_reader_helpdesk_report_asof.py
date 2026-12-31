"""Past-day helpdesk report stands on that day.

Hand calculation: HD-1 opened 2026-03-02, due 2026-03-06, assigned,
one update 2026-03-04. HD-2 opened 2026-03-03, due 2026-03-20,
unassigned. On 2026-03-31 both are open and overdue (both due dates
passed), one unassigned, nothing resolved. April then resolves HD-1
on 2026-04-10 (39 days after opening), cancels HD-2 on 2026-04-12,
opens HD-3 on 2026-04-15 due 2026-04-20, and closes HD-1 on
2026-04-20. March must not move; on 2026-04-15 HD-1 is resolved but
not yet closed; on 2026-04-30 totals are 3 tickets, 1 open (HD-3,
overdue), 1 closed, 1 cancelled, average resolution 39.0 days.
"""

from casebridge import helpdesk
from tests.conftest import ACTOR


def test_past_day_helpdesk_report_keeps_that_day(clinic):
    store = clinic["store"]
    reporter, assignee = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    first = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-1",
        reported_by_staff_id=reporter,
        subject="laptop",
        category="hardware",
        priority="high",
        opened_on="2026-03-02",
        due_on="2026-03-06",
        assignee_staff_id=assignee,
    )
    second = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-2",
        reported_by_staff_id=reporter,
        subject="mail",
        category="software",
        priority="normal",
        opened_on="2026-03-03",
        due_on="2026-03-20",
    )
    helpdesk.add_update(
        store, ACTOR, first["id"], author_staff_id=assignee, body="looking", created_on="2026-03-04"
    )
    march = helpdesk.helpdesk_report(store, as_of="2026-03-31")
    assert march["totals"] == {
        "tickets": 2,
        "open": 2,
        "overdue": 2,
        "unassigned": 1,
        "resolved": 0,
        "closed": 0,
        "cancelled": 0,
        "average_resolution_days": None,
        "resolved_within_sla": 0,
    }

    helpdesk.add_update(
        store, ACTOR, first["id"], author_staff_id=assignee, body="later", created_on="2026-04-09"
    )
    helpdesk.set_ticket_status(
        store, ACTOR, first["id"], status="resolved", resolution="fixed", on="2026-04-10"
    )
    helpdesk.set_ticket_status(
        store, ACTOR, second["id"], status="cancelled", resolution="duplicate", on="2026-04-12"
    )
    helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-3",
        reported_by_staff_id=reporter,
        subject="network",
        category="network",
        priority="low",
        opened_on="2026-04-15",
        due_on="2026-04-20",
    )

    assert helpdesk.helpdesk_report(store, as_of="2026-03-31") == march
    mid_april = helpdesk.helpdesk_report(store, as_of="2026-04-15")
    assert mid_april["totals"]["resolved"] == 1
    assert mid_april["totals"]["closed"] == 0
    assert [e["code"] for e in helpdesk.list_tickets(store, status="open", as_of="2026-03-31")] == [
        "HD-2"
    ]

    helpdesk.set_ticket_status(store, ACTOR, first["id"], status="closed", on="2026-04-20")
    assert helpdesk.helpdesk_report(store, as_of="2026-03-31") == march
    april = helpdesk.helpdesk_report(store, as_of="2026-04-30")
    assert april["totals"] == {
        "tickets": 3,
        "open": 1,
        "overdue": 1,
        "unassigned": 1,
        "resolved": 0,
        "closed": 1,
        "cancelled": 1,
        "average_resolution_days": 39.0,
        "resolved_within_sla": 0,
    }
