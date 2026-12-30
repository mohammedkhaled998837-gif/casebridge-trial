"""Future-dated education steps are refused by name (money-seven case 3).

Hand calculation: a module whose review fell due 29 days ago is
overdue today. A review, activation, or session delivery dated
17 days ahead has not happened, so none of them may clear that
overdue state or record attendance today. The same steps dated
today record exactly once; a session planned ahead stays a plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import education
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_education_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    module = education.create_module(
        store,
        ACTOR,
        title="Tenant rights basics",
        topic="housing",
        learning_outcomes="Know notice periods",
        review_due_on=(today - timedelta(days=29)).isoformat(),
    )

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        education.review_module(
            store,
            ACTOR,
            module["id"],
            review_due_on=(today + timedelta(days=182)).isoformat(),
            on=future,
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        education.transition_module(store, ACTOR, module["id"], to_status="active", on=future)

    listed = education.list_modules(store)[0]
    assert listed["status"] == "draft"
    assert listed["reviewed_on"] is None
    assert listed["review_due_on"] == (today - timedelta(days=29)).isoformat()

    reviewed = education.review_module(
        store,
        ACTOR,
        module["id"],
        review_due_on=(today + timedelta(days=182)).isoformat(),
        on=today.isoformat(),
    )
    assert reviewed["reviewed_on"] == today.isoformat()
    active = education.transition_module(
        store, ACTOR, module["id"], to_status="active", on=today.isoformat()
    )
    assert active["status"] == "active"

    session = education.create_session(
        store,
        ACTOR,
        title="Housing session",
        starts_at=f"{future}T10:00:00+00:00",
        ends_at=f"{future}T12:00:00+00:00",
        module_id=module["id"],
        facilitator_staff_id=clinic["attorney"]["id"],
        capacity=20,
    )
    education.transition_session(store, ACTOR, session["id"], to_status="confirmed")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        education.transition_session(
            store, ACTOR, session["id"], to_status="delivered", on=future, actual_attendance=12
        )
    listed_session = education.list_sessions(store)[0]
    assert listed_session["status"] == "confirmed"
    assert listed_session["delivered_on"] is None
    assert listed_session["actual_attendance"] is None
