"""Reader: adjustment steps that already happened cannot be future-dated.

Hand check: a request dated 17 days after today, and a decision,
review or ending dated 17 days after today, must each be refused by
field name and record nothing. The same steps dated in the past go
through: requested 2026-12-01, agreed 2026-12-02 with a planned
review on 2027-06-01 (a plan, still legal), reviewed 2026-12-20
continuing to a next review on 2027-06-01, then ended 2026-12-21.
"""

from datetime import date, timedelta

import pytest

from casebridge import access_adjustments
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person


def test_future_adjustment_steps_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    person = make_person(store)
    with pytest.raises(ValidationError, match="requested_on cannot be in the future"):
        access_adjustments.add_adjustment(
            store,
            ACTOR,
            kind="document_format",
            detail="large print 18pt",
            person_id=person["id"],
            requested_on=future,
        )
    assert access_adjustments.list_adjustments(store) == []

    adjustment = access_adjustments.add_adjustment(
        store,
        ACTOR,
        kind="document_format",
        detail="large print 18pt",
        person_id=person["id"],
        requested_on="2026-12-01",
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        access_adjustments.decide_adjustment(
            store, ACTOR, adjustment["id"], outcome="agreed", review_on="2027-06-01", on=future
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        access_adjustments.end_adjustment(
            store, ACTOR, adjustment["id"], on=future, note="no longer needed"
        )
    detail = access_adjustments.list_adjustments(store)[0]
    assert detail["status"] == "requested" and detail["reviews"] == 0

    agreed = access_adjustments.decide_adjustment(
        store, ACTOR, adjustment["id"], outcome="agreed", review_on="2027-06-01", on="2026-12-02"
    )
    assert agreed["status"] == "agreed" and agreed["review_on"] == "2027-06-01"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        access_adjustments.review_adjustment(
            store,
            ACTOR,
            adjustment["id"],
            reviewed_by_staff_id=clinic["supervisor"]["id"],
            outcome="continue",
            next_review_on="2027-12-01",
            on=future,
        )
    reviewed = access_adjustments.review_adjustment(
        store,
        ACTOR,
        adjustment["id"],
        reviewed_by_staff_id=clinic["supervisor"]["id"],
        outcome="continue",
        next_review_on="2027-06-01",
        on="2026-12-20",
    )
    assert reviewed["reviews"] == 1 and reviewed["status"] == "agreed"
    ended = access_adjustments.end_adjustment(
        store, ACTOR, adjustment["id"], on="2026-12-21", note="no longer needed"
    )
    assert ended["status"] == "ended" and ended["ended_on"] == "2026-12-21"
