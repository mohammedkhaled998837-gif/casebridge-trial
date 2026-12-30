"""Reader: a data request cannot be received or handled tomorrow.

Hand check: received 2026-12-20 with a 30-day deadline, due is
2027-01-19. A received date, identity check, extension, or
completion after today is refused by field name and records
nothing; the same steps dated in the past pass.
"""

from datetime import date, timedelta

import pytest

from casebridge import data_protection as dp
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_data_request_dates_refused_by_name(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        dp.add_request(
            store, ACTOR, kind="access", requester_name="Test Person", received_on=FUTURE
        )
    assert dp.list_requests(store) == []

    request = dp.add_request(
        store,
        ACTOR,
        kind="access",
        requester_name="Test Person",
        received_on="2026-12-20",
        due_days=30,
    )
    assert request["due_on"] == "2027-01-19"

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        dp.verify_identity(store, ACTOR, request["id"], method="Passport seen", on=FUTURE)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        dp.extend_request(
            store, ACTOR, request["id"], extension_days=10, reason="Complex", on=FUTURE
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        dp.transition_request(store, ACTOR, request["id"], to_status="withdrawn", on=FUTURE)

    detail = dp.list_requests(store)[0]
    assert detail["status"] == "received"
    assert detail["identity_verified_on"] is None
    assert detail["due_on"] == "2027-01-19"
    assert detail["extension_days"] == 0

    verified = dp.verify_identity(
        store, ACTOR, request["id"], method="Passport seen", on="2026-12-22"
    )
    assert verified["identity_verified_on"] == "2026-12-22"
    extended = dp.extend_request(
        store, ACTOR, request["id"], extension_days=10, reason="Complex", on="2026-12-23"
    )
    assert extended["due_on"] == "2027-01-29"
    done = dp.transition_request(
        store,
        ACTOR,
        request["id"],
        to_status="completed",
        on="2026-12-29",
        outcome_note="Copy supplied",
    )
    assert done["status"] == "completed"
    assert done["completed_on"] == "2026-12-29"
