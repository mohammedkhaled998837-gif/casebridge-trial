"""Reader: matter steps that already happened cannot be future-dated.

Hand check: a matter opened 2026-12-20 and closed 2026-12-28 was
open for 8 days. Opening, correcting the opened date, closing, or
recording the outcome 17 days after today must be refused by field
name and record nothing; the same steps dated in the past go
through. A future deadline stays legal: that is a plan.
"""

from datetime import date, timedelta

import pytest
from conftest import ACTOR, CHOICES, make_person

from casebridge import intakes, matters
from casebridge.errors import ValidationError


def test_future_matter_steps_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        received_on="2026-12-19",
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    with pytest.raises(ValidationError, match="opened_on cannot be in the future"):
        intakes.accept_intake(
            store,
            ACTOR,
            intake["id"],
            title="Sam Lee matter",
            opened_on=future,
            lead_staff_id=clinic["attorney"]["id"],
        )
    assert matters.list_matters(store) == []

    matter = intakes.accept_intake(
        store,
        ACTOR,
        intake["id"],
        title="Sam Lee matter",
        opened_on="2026-12-20",
        lead_staff_id=clinic["attorney"]["id"],
    )
    assert matter["status"] == "open" and matter["opened_on"] == "2026-12-20"

    with pytest.raises(ValidationError, match="opened_on cannot be in the future"):
        matters.update_matter(store, ACTOR, matter["id"], opened_on=future)
    with pytest.raises(ValidationError, match="closed_on cannot be in the future"):
        matters.close_matter(
            store,
            ACTOR,
            matter["id"],
            closed_on=future,
            reason="Done",
            force_reason="reader test",
            outcome_code="advice_only",
        )
    still_open = matters.get_matter(store, matter["id"])
    assert still_open["status"] == "open"
    assert still_open["opened_on"] == "2026-12-20" and still_open["closed_on"] is None

    closed = matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-12-28",
        reason="Done",
        force_reason="reader test",
    )
    assert closed["status"] == "closed" and closed["closed_on"] == "2026-12-28"

    with pytest.raises(ValidationError, match="recorded_on cannot be in the future"):
        matters.record_outcome(
            store, ACTOR, matter["id"], outcome_code="advice_only", recorded_on=future
        )
    assert matters.get_matter(store, matter["id"])["outcome_recorded_on"] is None

    outcome = matters.record_outcome(
        store, ACTOR, matter["id"], outcome_code="advice_only", recorded_on="2026-12-29"
    )
    assert outcome["outcome_code"] == "advice_only"
    assert outcome["outcome_recorded_on"] == "2026-12-29"
