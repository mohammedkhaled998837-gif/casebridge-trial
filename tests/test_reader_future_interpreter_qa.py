"""Future-dated interpreter QA steps must not make anyone eligible today.

Hand calculation: an interpreter with no credential and no review is
ineligible for exactly two reasons. A qualification issued and
verified 17 days from now, plus a passing review dated the same
future day, must be refused by field name and record nothing, so
eligibility stays False with both reasons. The same steps dated
today (expiry still a future plan) make her eligible. A high
feedback received in the future and its future resolution are
likewise refused; received and resolved today, eligibility returns.
"""

from datetime import date, timedelta

import pytest

from casebridge import interpreter_qa as qa
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_qa_steps_refused_by_name(clinic):
    store = clinic["store"]
    interp_id = clinic["interpreter"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    today = date.today().isoformat()
    expires = (date.today() + timedelta(days=365)).isoformat()

    assert qa.eligibility(store, interp_id)["eligible"] is False
    assert len(qa.eligibility(store, interp_id)["reasons"]) == 2

    with pytest.raises(ValidationError, match="issued_on cannot be in the future"):
        qa.add_credential(
            store, ACTOR, interpreter_id=interp_id, issued_on=future, expires_on=expires
        )
    with pytest.raises(ValidationError, match="verified_on cannot be in the future"):
        qa.add_credential(
            store,
            ACTOR,
            interpreter_id=interp_id,
            issued_on=today,
            expires_on=expires,
            verified_on=future,
        )
    assert qa.list_credentials(store, interpreter_id=interp_id) == []

    credential = qa.add_credential(
        store, ACTOR, interpreter_id=interp_id, issued_on=today, expires_on=expires
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        qa.verify_credential(store, ACTOR, credential["id"], on=future)
    qa.verify_credential(store, ACTOR, credential["id"], on=today)

    with pytest.raises(ValidationError, match="reviewed_on cannot be in the future"):
        qa.record_review(
            store,
            ACTOR,
            interpreter_id=interp_id,
            accuracy=5,
            terminology=5,
            conduct=5,
            reviewed_on=future,
        )
    assert qa.eligibility(store, interp_id)["eligible"] is False
    review = qa.record_review(
        store,
        ACTOR,
        interpreter_id=interp_id,
        accuracy=5,
        terminology=5,
        conduct=5,
        reviewed_on=today,
    )
    assert review["result"] == "pass"
    assert qa.eligibility(store, interp_id)["eligible"] is True

    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        qa.log_feedback(store, ACTOR, interpreter_id=interp_id, severity="high", received_on=future)
    feedback = qa.log_feedback(
        store, ACTOR, interpreter_id=interp_id, severity="high", received_on=today
    )
    assert qa.eligibility(store, interp_id)["eligible"] is False
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        qa.resolve_feedback(store, ACTOR, feedback["id"], resolution="done", on=future)
    assert qa.eligibility(store, interp_id)["eligible"] is False
    qa.resolve_feedback(store, ACTOR, feedback["id"], resolution="done", on=today)
    assert qa.eligibility(store, interp_id)["eligible"] is True
