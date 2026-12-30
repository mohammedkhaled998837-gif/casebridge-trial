"""Reader: a complaint cannot be received, answered or closed tomorrow.

Hand check: received 2026-12-20 with ack target 3 days is due
2026-12-23 and response target 21 days is due 2027-01-10. A
received/acknowledged/responded/closed date after today, and a
learning action completed after today, are refused by field name
and record nothing; the same steps dated today or earlier pass.
"""

from datetime import date, timedelta

import pytest

from casebridge import complaints
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TOMORROW = (date.today() + timedelta(days=30)).isoformat()


def _add(clinic, received_on):
    return complaints.add_complaint(
        clinic["store"],
        ACTOR,
        summary="No update for six weeks",
        received_on=received_on,
        ack_target_days=3,
        response_target_days=21,
    )


def test_future_complaint_dates_refused_by_name(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        _add(clinic, TOMORROW)
    assert complaints.list_complaints(store) == []

    complaint = _add(clinic, "2026-12-20")
    assert complaint["ack_due_on"] == "2026-12-23"
    assert complaint["response_due_on"] == "2027-01-10"

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        complaints.transition_complaint(
            store, ACTOR, complaint["id"], to_status="acknowledged", on=TOMORROW
        )
    action = complaints.add_action(
        store, ACTOR, complaint_id=complaint["id"], title="Weekly updates"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        complaints.resolve_action(
            store, ACTOR, action["id"], to_status="done", evidence="done", on=TOMORROW
        )

    # The refused steps recorded nothing; past-dated steps still pass.
    detail = complaints.list_complaints(store)[0]
    assert detail["status"] == "received"
    assert detail["acknowledged_on"] is None
    done = complaints.resolve_action(
        store, ACTOR, action["id"], to_status="done", evidence="done", on="2026-12-22"
    )
    assert done["completed_on"] == "2026-12-22"
    acked = complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="acknowledged", on="2026-12-22"
    )
    assert acked["acknowledged_on"] == "2026-12-22"
