"""Complaints: independence, targets, outcomes, learning actions."""

import pytest

from casebridge import complaints
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter, make_person


def _complaint(clinic, **kw):
    kw.setdefault("summary", "No update for six weeks")
    kw.setdefault("received_on", "2026-01-10")
    kw.setdefault("ack_target_days", 3)
    kw.setdefault("response_target_days", 21)
    return complaints.add_complaint(clinic["store"], ACTOR, **kw)


def test_handler_cannot_be_matter_lead(clinic):
    person, _, matter = make_matter(clinic)
    with pytest.raises(RuleError):
        _complaint(clinic, matter_id=matter["id"], handler_staff_id=clinic["attorney"]["id"])
    complaint = _complaint(
        clinic, matter_id=matter["id"], handler_staff_id=clinic["supervisor"]["id"]
    )
    assert complaint["person_id"] == person["id"]  # derived from matter
    assert complaint["ack_due_on"] == "2026-01-13"  # hand: Jan 10 + clinic ack 3
    assert complaint["response_due_on"] == "2026-01-31"  # hand: Jan 10 + clinic response 21
    other = make_person(clinic["store"], name="Other Person")
    with pytest.raises(RuleError):
        _complaint(clinic, matter_id=matter["id"], person_id=other["id"])


def test_target_validation(clinic):
    with pytest.raises(ValidationError):
        _complaint(clinic, ack_target_days=30, response_target_days=7)
    with pytest.raises(ValidationError):
        _complaint(clinic, category="rudeness")
    with pytest.raises(ValidationError):
        _complaint(clinic, summary="  ")


def test_lifecycle_response_and_close(clinic):
    complaint = _complaint(clinic, category="delay")
    store = clinic["store"]
    acked = complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="acknowledged", on="2026-01-13"
    )
    assert acked["acknowledged_on"] == "2026-01-13"
    with pytest.raises(ValidationError):  # response needs summary + outcome
        complaints.transition_complaint(store, ACTOR, complaint["id"], to_status="responded")
    responded = complaints.transition_complaint(
        store,
        ACTOR,
        complaint["id"],
        to_status="responded",
        on="2026-01-30",
        response_summary="Apologised and explained delay",
        outcome="partly_upheld",
    )
    assert responded["responded_on"] == "2026-01-30"
    closed = complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="closed", on="2026-02-02"
    )
    assert closed["closed_on"] == "2026-02-02" and closed["outcome"] == "partly_upheld"
    with pytest.raises(StateError):
        complaints.transition_complaint(store, ACTOR, complaint["id"], to_status="escalated")


def test_close_blocked_by_open_learning_action(clinic):
    complaint = _complaint(clinic)
    store = clinic["store"]
    action = complaints.add_action(
        store,
        ACTOR,
        complaint_id=complaint["id"],
        title="Weekly update template",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-02-01",
    )
    complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="investigating", on="2026-01-12"
    )
    complaints.transition_complaint(
        store,
        ACTOR,
        complaint["id"],
        to_status="responded",
        on="2026-01-20",
        response_summary="Upheld",
        outcome="upheld",
    )
    with pytest.raises(RuleError):
        complaints.transition_complaint(store, ACTOR, complaint["id"], to_status="closed")
    with pytest.raises(ValidationError):  # done needs evidence
        complaints.resolve_action(store, ACTOR, action["id"], to_status="done")
    complaints.resolve_action(
        store, ACTOR, action["id"], to_status="done", evidence="Template in use since 2026-01-25"
    )
    closed = complaints.transition_complaint(store, ACTOR, complaint["id"], to_status="closed")
    assert closed["status"] == "closed"


def test_withdrawn_can_close_without_response(clinic):
    complaint = _complaint(clinic)
    closed = complaints.transition_complaint(
        clinic["store"],
        ACTOR,
        complaint["id"],
        to_status="closed",
        outcome="withdrawn",
        on="2026-01-12",
    )
    assert closed["outcome"] == "withdrawn" and closed["responded_on"] is None


def test_report_overdue_and_medians(clinic):
    store = clinic["store"]
    stale = _complaint(clinic, summary="Unanswered")
    done = _complaint(clinic, summary="Handled", category="communication")
    complaints.transition_complaint(
        store, ACTOR, done["id"], to_status="acknowledged", on="2026-01-12"
    )
    complaints.transition_complaint(
        store,
        ACTOR,
        done["id"],
        to_status="responded",
        on="2026-01-24",
        response_summary="Resolved",
        outcome="resolved_informally",
    )
    report = complaints.complaints_report(store, as_of="2026-03-01")
    assert report["totals"]["ack_overdue"] == 1
    assert report["totals"]["response_overdue"] == 1
    assert report["ack_overdue"][0]["id"] == stale["id"]
    assert report["median_days_to_acknowledge"] == 2
    assert report["median_days_to_respond"] == 14
    assert report["by_category"] == {"service": 1, "communication": 1}
    assert report["totals"]["unassigned_open"] == 1


def test_targets_are_clinic_choices_never_invented(clinic):
    import inspect

    params = inspect.signature(complaints.add_complaint).parameters
    assert params["ack_target_days"].default is inspect.Parameter.empty
    assert params["response_target_days"].default is inspect.Parameter.empty
    complaint = _complaint(clinic, ack_target_days=3, response_target_days=21)
    # Hand: received 2026-01-10, +3 days = 2026-01-13, +21 = 2026-01-31.
    assert complaint["ack_target_days"] == 3
    assert complaint["response_target_days"] == 21
    assert complaint["ack_due_on"] == "2026-01-13"
    assert complaint["response_due_on"] == "2026-01-31"
