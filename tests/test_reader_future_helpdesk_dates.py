"""A helpdesk ticket cannot be opened, updated or resolved tomorrow.

Hand calculation: a ticket opened 29 days ago and due 20 days ago is
overdue today with age 29. Dating its opening, an update, or its
resolution 17 days ahead must be refused by field name and record
nothing, so it stays open and overdue; resolving it today records
exactly 29 resolution days. The due date itself is a plan and may
stay in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import helpdesk
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_helpdesk_dates_are_refused_by_name(clinic):
    store = clinic["store"]
    reporter, assignee = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    opened = (today - timedelta(days=29)).isoformat()
    due = (today - timedelta(days=20)).isoformat()

    with pytest.raises(ValidationError, match="opened_on cannot be in the future"):
        helpdesk.add_ticket(
            store,
            ACTOR,
            code="HD-F",
            reported_by_staff_id=reporter,
            subject="future ticket",
            category="hardware",
            priority="high",
            opened_on=future,
            due_on=(today + timedelta(days=20)).isoformat(),
        )
    assert helpdesk.helpdesk_report(store)["totals"]["tickets"] == 0

    ticket = helpdesk.add_ticket(
        store,
        ACTOR,
        code="HD-1",
        reported_by_staff_id=reporter,
        subject="printer",
        category="printing",
        priority="high",
        opened_on=opened,
        due_on=due,
        assignee_staff_id=assignee,
    )
    with pytest.raises(ValidationError, match="created_on cannot be in the future"):
        helpdesk.add_update(
            store, ACTOR, ticket["id"], author_staff_id=assignee, body="note", created_on=future
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        helpdesk.set_ticket_status(
            store, ACTOR, ticket["id"], status="resolved", resolution="fixed", on=future
        )

    report = helpdesk.helpdesk_report(store)
    assert report["totals"]["open"] == 1
    assert report["totals"]["overdue"] == 1
    assert report["totals"]["resolved"] == 0
    assert report["tickets"][0]["age_days"] == 29
    assert report["tickets"][0]["updates"] == 0

    resolved = helpdesk.set_ticket_status(
        store, ACTOR, ticket["id"], status="resolved", resolution="fixed", on=today.isoformat()
    )
    assert resolved["status"] == "resolved"
    assert helpdesk.helpdesk_report(store)["totals"]["average_resolution_days"] == 29.0
