"""Reader defect (money-seven case 3): volunteer steps that already
happened cannot be dated tomorrow.

Hand check: a volunteer who applied 2026-12-20 moves to screening
2026-12-21, and induction completed 2026-12-22 with 12 valid months
expires 2027-12-22. A pipeline transition, a training completion and
an externally recorded training dated 17 days after today must be
refused by field name with nothing recorded, while scheduling a
training for a future day is a plan and stays legal.
"""

from datetime import date, timedelta

import pytest

from casebridge import volunteers
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_volunteer_steps_refused_by_name(clinic):
    store = clinic["store"]
    vol = volunteers.add_volunteer(
        store,
        ACTOR,
        full_name="Vera Vol",
        applied_on="2026-12-20",
        languages="en",
        skills="housing",
    )

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="screening", on=FUTURE)
    assert volunteers.get_volunteer(store, vol["id"])["status"] == "applicant"

    moved = volunteers.transition_volunteer(
        store, ACTOR, vol["id"], to_status="screening", on="2026-12-21"
    )
    assert moved["status"] == "screening"

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        volunteers.record_training(
            store,
            ACTOR,
            vol["id"],
            kind="induction",
            course="induction basics",
            completed_on=FUTURE,
            valid_months=12,
        )
    count = store.conn.execute("SELECT COUNT(*) AS n FROM volunteer_trainings").fetchone()["n"]
    assert count == 0

    planned = volunteers.schedule_training(
        store,
        ACTOR,
        vol["id"],
        kind="safeguarding",
        course="safeguarding basics",
        scheduled_on=FUTURE,
    )
    assert planned["status"] == "scheduled"

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        volunteers.complete_training(
            store, ACTOR, planned["id"], completed_on=FUTURE, valid_months=12
        )
    row = store.conn.execute(
        "SELECT status, completed_on FROM volunteer_trainings WHERE id = ?", (planned["id"],)
    ).fetchone()
    assert row["status"] == "scheduled"
    assert row["completed_on"] is None

    done = volunteers.record_training(
        store,
        ACTOR,
        vol["id"],
        kind="induction",
        course="induction basics",
        completed_on="2026-12-22",
        valid_months=12,
    )
    assert done["status"] == "completed"
    assert done["completed_on"] == "2026-12-22"
    assert done["expires_on"] == "2027-12-22"
