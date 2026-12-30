"""Future-dated DSE assessment/completion refused by name.

Hand calculation: an assessment dated 17 days ahead must record
nothing, so assessed_staff stays 0 and never_assessed stays 2. A
real assessment today then succeeds, its action due today completed
17 days ahead is refused and stays open (open_actions 1), and
completing it today closes it with days_late 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import dse
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_assessment_and_completion_refused_by_name(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="assessed_on cannot be in the future"):
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=attorney,
            assessed_by_staff_id=supervisor,
            assessed_on=future,
            review_interval_days=365,
        )
    totals = dse.dse_report(store)["totals"]
    assert totals["assessed_staff"] == 0 and totals["never_assessed"] == 2
    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on=date.today().isoformat(),
        review_interval_days=365,
    )
    action = dse.add_action(
        store,
        ACTOR,
        assessment["id"],
        title="Monitor riser",
        owner_staff_id=supervisor,
        due_on=date.today().isoformat(),
    )
    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        dse.complete_action(store, ACTOR, action["id"], completed_on=future)
    assert dse.dse_report(store)["totals"]["open_actions"] == 1
    done = dse.complete_action(store, ACTOR, action["id"], completed_on=date.today().isoformat())
    assert done["status"] == "completed" and done["days_late"] == 0
