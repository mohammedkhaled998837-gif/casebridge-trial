"""A continuity exercise or action completion dated tomorrow has
not happened yet: it must be refused by field name, so an overdue
action cannot be closed today by naming a future completion day
and an exercise cannot appear in today's report before it is run.
The action due date stays a plan and may be in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import continuity
from casebridge.errors import ValidationError

ACTOR = "coordinator"


def test_future_exercise_and_completion_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="exercised_on cannot be in the future"):
        continuity.record_exercise(
            store, ACTOR, reference="bc-future", led_by_staff_id=staff, exercised_on=future
        )
    assert continuity.list_exercises(store) == []

    exercise = continuity.record_exercise(
        store, ACTOR, reference="bc-1", led_by_staff_id=staff, exercised_on="2026-11-01"
    )
    action = continuity.add_action(
        store,
        ACTOR,
        exercise["id"],
        owner_staff_id=staff,
        action_detail="service generator",
        due_on="2026-12-01",
    )
    assert action["overdue"] is True

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        continuity.complete_action(store, ACTOR, action["id"], completed_on=future)

    report = continuity.continuity_report(store)
    assert [row["action_id"] for row in report["overdue_actions"]] == [action["id"]]

    done = continuity.complete_action(store, ACTOR, action["id"])
    assert done["status"] == "completed"
    assert done["completed_on"] == date.today().isoformat()
    assert done["overdue"] is False
