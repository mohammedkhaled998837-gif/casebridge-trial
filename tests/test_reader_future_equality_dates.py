"""Future-dated equality consent, withdrawal and action steps are refused.

Hand calculation: consent given today records one consented profile
with its characteristic; a consent, withdrawal or action completion
dated 17 days ahead has not happened, so each is refused by field
name and records nothing -- the profile stays consented with its
characteristic, and the action stays open (open_actions == 1).
The same withdrawal and completion today then record exactly once:
characteristics erased to unknown and open_actions == 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import equality
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_consent_withdrawal_and_action_refused_by_name(clinic):
    store = clinic["store"]
    person = make_person(store)
    with pytest.raises(ValidationError, match="consent_on cannot be in the future"):
        equality.set_profile(
            store, ACTOR, person_id=person["id"], consent_on=FUTURE, gender="female"
        )
    assert equality.list_profiles(store) == []

    profile = equality.set_profile(
        store, ACTOR, person_id=person["id"], consent_on=date.today().isoformat(), gender="female"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        equality.withdraw_profile(store, ACTOR, profile["id"], on=FUTURE)
    kept = equality.show_profile(store, ACTOR, profile["id"])
    assert kept["consent_status"] == "consented"
    assert kept["gender"] == "female"

    action = equality.create_action(store, ACTOR, dimension="gender", title="Review form")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        equality.transition_action(
            store, ACTOR, action["id"], to_status="done", evidence="published", on=FUTURE
        )
    assert equality.equality_report(store, small_cell_threshold=5)["open_actions"] == 1

    withdrawn = equality.withdraw_profile(store, ACTOR, profile["id"])
    assert withdrawn["consent_status"] == "withdrawn"
    assert withdrawn["gender"] == "unknown"
    done = equality.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="published"
    )
    assert done["completed_on"] == date.today().isoformat()
    assert equality.equality_report(store, small_cell_threshold=5)["open_actions"] == 0
