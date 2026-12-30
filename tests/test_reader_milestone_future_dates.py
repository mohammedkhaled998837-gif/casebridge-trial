"""A milestone submission/verification is something that happened.

Hand check: today is T. Submitting with on=T+30 claims evidence was
sent next month; verifying with on=T+30 claims it was checked next
month; verifying five days before the recorded submission day is
impossible. All three are refused by name and nothing moves, while
submitting and verifying today still work.
"""

from datetime import date, timedelta

import pytest

from casebridge import funding, grant_milestones, programmes
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _milestone(store):
    programme = programmes.add_programme(
        store, ACTOR, name="Housing programme", issue_area="housing"
    )
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Trust",
        currency="EGP",
        amount_cents=5_000_000,
        ends_on="2027-12-31",
    )
    return grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Q1 report", kind="report"
    )


def test_future_submission_and_verification_refused_by_name(clinic):
    store = clinic["store"]
    milestone = _milestone(store)
    future = (date.today() + timedelta(days=30)).isoformat()
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        grant_milestones.submit_milestone(
            store, ACTOR, milestone["id"], evidence_ref="doc-1", on=future
        )
    submitted = grant_milestones.submit_milestone(
        store,
        ACTOR,
        milestone["id"],
        evidence_ref="doc-1",
        submitted_by_staff_id=clinic["attorney"]["id"],
        on=date.today().isoformat(),
    )
    assert submitted["status"] == "submitted"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        grant_milestones.verify_milestone(
            store,
            ACTOR,
            milestone["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on=future,
        )
    before = (date.today() - timedelta(days=5)).isoformat()
    with pytest.raises(ValidationError, match="before it was submitted"):
        grant_milestones.verify_milestone(
            store,
            ACTOR,
            milestone["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on=before,
        )
    verified = grant_milestones.verify_milestone(
        store,
        ACTOR,
        milestone["id"],
        verified_by_staff_id=clinic["supervisor"]["id"],
        on=date.today().isoformat(),
    )
    assert verified["status"] == "verified"
