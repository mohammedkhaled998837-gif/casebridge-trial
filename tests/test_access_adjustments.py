"""Reasonable adjustments: one subject, decision, review cycle."""

import pytest

from casebridge import access_adjustments
from casebridge.errors import StateError, ValidationError
from tests.conftest import ACTOR, make_person


def test_adjustment_lifecycle(clinic):
    store = clinic["store"]
    person = make_person(store)
    adjustment = access_adjustments.add_adjustment(
        store,
        ACTOR,
        kind="document_format",
        detail="large print 18pt",
        person_id=person["id"],
        requested_on="2026-12-01",
    )
    assert adjustment["subject_kind"] == "person"
    agreed = access_adjustments.decide_adjustment(
        store, ACTOR, adjustment["id"], outcome="agreed", review_on="2027-06-01", on="2026-12-02"
    )
    assert agreed["status"] == "agreed"
    reviewed = access_adjustments.review_adjustment(
        store,
        ACTOR,
        adjustment["id"],
        reviewed_by_staff_id=clinic["supervisor"]["id"],
        outcome="continue",
        next_review_on="2027-12-01",
        on="2027-05-20",
    )
    assert reviewed["reviews"] == 1
    assert reviewed["review_on"] == "2027-12-01"
    ended = access_adjustments.review_adjustment(
        store,
        ACTOR,
        adjustment["id"],
        reviewed_by_staff_id=clinic["supervisor"]["id"],
        outcome="end",
        on="2027-11-01",
    )
    assert ended["status"] == "ended"
    report = access_adjustments.adjustments_report(store, as_of="2027-11-02")
    assert "large print" not in str(report)
    assert report["totals"]["ended"] == 1


def test_exactly_one_subject(clinic):
    store = clinic["store"]
    person = make_person(store)
    with pytest.raises(ValidationError):
        access_adjustments.add_adjustment(store, ACTOR, kind="appointment", detail="extra time")
    with pytest.raises(ValidationError):
        access_adjustments.add_adjustment(
            store,
            ACTOR,
            kind="appointment",
            detail="extra time",
            person_id=person["id"],
            staff_id=clinic["attorney"]["id"],
        )


def test_agreement_needs_review_date_and_overdue_surfaces(clinic):
    store = clinic["store"]
    adjustment = access_adjustments.add_adjustment(
        store,
        ACTOR,
        kind="physical_access",
        detail="ground-floor room",
        staff_id=clinic["attorney"]["id"],
        requested_on="2026-01-05",
    )
    with pytest.raises(ValidationError):
        access_adjustments.decide_adjustment(store, ACTOR, adjustment["id"], outcome="agreed")
    access_adjustments.decide_adjustment(
        store, ACTOR, adjustment["id"], outcome="agreed", review_on="2026-07-01", on="2026-01-06"
    )
    report = access_adjustments.adjustments_report(store, as_of="2026-08-01")
    assert report["totals"]["review_overdue"] == 1
    assert report["agreed_by_kind"] == {"physical_access": 1}
    with pytest.raises(StateError):
        access_adjustments.decide_adjustment(
            store, ACTOR, adjustment["id"], outcome="declined", note="no"
        )


def test_update_detail(clinic):
    store = clinic["store"]
    person = make_person(store)
    adjustment = access_adjustments.add_adjustment(
        store, ACTOR, kind="document_format", detail="large print", person_id=person["id"]
    )
    updated = access_adjustments.update_detail(
        store, ACTOR, adjustment["id"], detail="large print 20pt"
    )
    assert updated["detail"] == "large print 20pt"
