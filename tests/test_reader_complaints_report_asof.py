"""Past-day complaints report stands on that day.

Hand numbers: a delay complaint received 2026-03-02, ack target 3
days (due 03-05), response target 10 days (due 03-12), learning
action due 03-20. On 03-31 it is open, ack and response overdue,
one overdue action, no outcome, no medians. April acknowledges
04-05 (34 days), responds 04-10 (39 days, upheld), finishes the
action 04-12 and closes 04-15; a second complaint arrives 04-20.
The March report must not move; April shows both, one closed.
"""

from casebridge import complaints
from tests.conftest import ACTOR


def test_past_day_complaints_report_keeps_that_day(clinic):
    store = clinic["store"]
    march = complaints.add_complaint(
        store,
        ACTOR,
        summary="No update",
        received_on="2026-03-02",
        ack_target_days=3,
        response_target_days=10,
        category="delay",
    )
    action = complaints.add_action(
        store, ACTOR, complaint_id=march["id"], title="Fix updates", due_on="2026-03-20"
    )
    before = complaints.complaints_report(store, as_of="2026-03-31")
    assert before["totals"] == {
        "complaints": 1,
        "open": 1,
        "closed": 0,
        "ack_overdue": 1,
        "response_overdue": 1,
        "unassigned_open": 1,
        "overdue_actions": 1,
    }
    assert before["by_category"] == {"delay": 1}
    assert before["by_outcome"] == {}
    assert before["median_days_to_acknowledge"] is None
    assert before["median_days_to_respond"] is None

    complaints.transition_complaint(
        store, ACTOR, march["id"], to_status="acknowledged", on="2026-04-05"
    )
    complaints.transition_complaint(
        store,
        ACTOR,
        march["id"],
        to_status="responded",
        on="2026-04-10",
        response_summary="Sorry",
        outcome="upheld",
    )
    complaints.resolve_action(
        store, ACTOR, action["id"], to_status="done", evidence="Done", on="2026-04-12"
    )
    complaints.transition_complaint(store, ACTOR, march["id"], to_status="closed", on="2026-04-15")
    complaints.add_complaint(
        store,
        ACTOR,
        summary="April complaint",
        received_on="2026-04-20",
        ack_target_days=3,
        response_target_days=10,
        category="service",
    )

    after = complaints.complaints_report(store, as_of="2026-03-31")
    assert after["totals"] == before["totals"]
    assert after["by_category"] == {"delay": 1}
    assert after["by_outcome"] == {}
    assert after["median_days_to_acknowledge"] is None
    assert after["median_days_to_respond"] is None
    assert [row["id"] for row in after["overdue_actions"]] == [action["id"]]
    assert after["overdue_actions"][0]["status"] == "open"
    listed = complaints.list_complaints(store, as_of="2026-03-31")
    assert [(row["id"], row["status"], row["days_open"]) for row in listed] == [
        (march["id"], "received", 29)
    ]
    assert complaints.list_complaints(store, status="closed", as_of="2026-03-31") == []

    april = complaints.complaints_report(store, as_of="2026-04-30")
    assert april["totals"]["complaints"] == 2
    assert april["totals"]["closed"] == 1
    assert april["totals"]["overdue_actions"] == 0
    assert april["by_outcome"] == {"upheld": 1}
    assert april["median_days_to_acknowledge"] == 34
    assert april["median_days_to_respond"] == 39
