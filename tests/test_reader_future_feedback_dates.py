"""Future-dated feedback steps are refused by name (money-seven case 3).

Hand calculation: a survey opened today with no preset window takes
today as opens_on. A response submitted 17 days ahead must be refused
and leave response_count at 0; a response today (overall 5) then
counts exactly once. Opening or closing 17 days ahead must likewise
be refused, leaving the status unchanged.
"""

from datetime import date, timedelta

import pytest

from casebridge import feedback
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_feedback_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    survey = feedback.create_survey(store, ACTOR, title="Satisfaction")

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        feedback.transition_survey(store, ACTOR, survey["id"], to_status="open", on=future)
    assert feedback.get_survey(store, survey["id"])["status"] == "draft"

    opened = feedback.transition_survey(
        store, ACTOR, survey["id"], to_status="open", on=today.isoformat()
    )
    assert opened["opens_on"] == today.isoformat()

    with pytest.raises(ValidationError, match="submitted_on cannot be in the future"):
        feedback.add_response(store, ACTOR, survey["id"], submitted_on=future, overall=5)
    assert feedback.get_survey(store, survey["id"])["response_count"] == 0

    feedback.add_response(store, ACTOR, survey["id"], submitted_on=today.isoformat(), overall=5)
    assert feedback.get_survey(store, survey["id"])["response_count"] == 1

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        feedback.transition_survey(store, ACTOR, survey["id"], to_status="closed", on=future)
    assert feedback.get_survey(store, survey["id"])["status"] == "open"
