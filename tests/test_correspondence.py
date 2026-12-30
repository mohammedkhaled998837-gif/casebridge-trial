"""Correspondence log: transitions, overdue, unassigned, medians."""

import pytest

from casebridge import correspondence
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _inbound(clinic, **kw):
    kw.setdefault("direction", "inbound")
    kw.setdefault("counterparty", "City Housing Office")
    kw.setdefault("subject", "Repair timeline letter")
    kw.setdefault("item_on", "2026-02-01")
    return correspondence.add_item(clinic["store"], ACTOR, **kw)


def test_inbound_flow_and_overdue(clinic):
    _, _, matter = make_matter(clinic)
    item = _inbound(clinic, matter_id=matter["id"], reference="CHO-1", response_due_on="2026-02-08")
    assert item["status"] == "logged"
    report = correspondence.correspondence_report(clinic["store"], as_of="2026-02-10")
    assert report["totals"]["response_overdue"] == 1
    assert report["totals"]["unassigned_inbound"] == 1
    assert report["totals"]["stale_unassigned_inbound"] == 1
    assigned = correspondence.assign_item(
        clinic["store"], ACTOR, item["id"], assigned_staff_id=clinic["attorney"]["id"]
    )
    assert assigned["status"] == "assigned"
    with pytest.raises(ValidationError):  # response needs a note
        correspondence.transition_item(
            clinic["store"], ACTOR, item["id"], to_status="responded", on="2026-02-11"
        )
    responded = correspondence.transition_item(
        clinic["store"],
        ACTOR,
        item["id"],
        to_status="responded",
        on="2026-02-11",
        response_note="Reply sent by post",
    )
    assert responded["response_days"] == 10 and not responded["response_overdue"]
    filed = correspondence.transition_item(
        clinic["store"], ACTOR, item["id"], to_status="filed", on="2026-02-12"
    )
    assert filed["status"] == "filed"
    with pytest.raises(StateError):
        correspondence.transition_item(
            clinic["store"], ACTOR, item["id"], to_status="responded", response_note="again"
        )


def test_reference_unique_and_restricted_needs_matter(clinic):
    _inbound(clinic, reference="REF-9")
    with pytest.raises(RuleError):
        _inbound(clinic, reference="REF-9")
    with pytest.raises(ValidationError):
        _inbound(clinic, confidentiality="restricted")
    with pytest.raises(ValidationError):
        _inbound(clinic, response_due_on="2026-01-01")
    with pytest.raises(ValidationError):
        _inbound(clinic, direction="sideways")


def test_outbound_awaiting_reply(clinic):
    item = correspondence.add_item(
        clinic["store"],
        ACTOR,
        direction="outbound",
        counterparty="Benefits Agency",
        subject="Evidence bundle",
        item_on="2026-02-01",
        channel="email",
    )
    with pytest.raises(ValidationError):  # awaiting needs a due date
        correspondence.transition_item(
            clinic["store"], ACTOR, item["id"], to_status="awaiting_response"
        )
    waiting = correspondence.transition_item(
        clinic["store"],
        ACTOR,
        item["id"],
        to_status="awaiting_response",
        response_due_on="2026-02-15",
    )
    assert waiting["status"] == "awaiting_response"
    report = correspondence.correspondence_report(clinic["store"], as_of="2026-02-20")
    assert report["totals"]["response_overdue"] == 1
    closed = correspondence.transition_item(
        clinic["store"],
        ACTOR,
        item["id"],
        to_status="closed_no_response",
        on="2026-02-21",
        response_note="Chased twice; closing log entry",
    )
    assert closed["status"] == "closed_no_response"


def test_report_median_and_filters(clinic):
    store = clinic["store"]
    for ref, responded in (("A", "2026-02-03"), ("B", "2026-02-06")):
        item = _inbound(clinic, reference=ref, assigned_staff_id=clinic["attorney"]["id"])
        assert item["status"] == "assigned"
        correspondence.transition_item(
            store, ACTOR, item["id"], to_status="responded", on=responded, response_note="Answered"
        )
    report = correspondence.correspondence_report(store, as_of="2026-02-10")
    assert report["median_inbound_response_days"] == 3.5
    assert report["by_status"] == {"responded": 2}
    assert len(correspondence.list_items(store, direction="inbound")) == 2
    assert correspondence.list_items(store, direction="outbound") == []
