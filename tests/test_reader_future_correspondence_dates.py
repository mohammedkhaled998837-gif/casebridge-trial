"""Reader: correspondence that already happened cannot be future-dated.

Hand calculation: an inbound item logged 10 days ago with a response
due 7 days after it; answering today is a 10-day response. Logging the
item 17 days in the future, or answering it 17 days in the future,
records compliance that has not happened yet (money-seven case 3) and
must be refused by field name with nothing recorded. The planned
response due date itself may stay in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import correspondence
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def _add(clinic, **kw):
    kw.setdefault("direction", "inbound")
    kw.setdefault("counterparty", "City Housing Office")
    kw.setdefault("subject", "Repair timeline letter")
    return correspondence.add_item(clinic["store"], ACTOR, **kw)


def test_future_correspondence_steps_refused_by_name(clinic):
    with pytest.raises(ValidationError, match="item_on cannot be in the future"):
        _add(clinic, item_on=FUTURE)
    assert correspondence.list_items(clinic["store"]) == []

    item_on = TODAY - timedelta(days=10)
    item = _add(
        clinic,
        item_on=item_on.isoformat(),
        response_due_on=(item_on + timedelta(days=7)).isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        correspondence.transition_item(
            clinic["store"],
            ACTOR,
            item["id"],
            to_status="responded",
            on=FUTURE,
            response_note="Reply sent by post",
        )
    still = correspondence.list_items(clinic["store"])[0]
    assert still["status"] == "logged" and still["responded_on"] is None

    responded = correspondence.transition_item(
        clinic["store"],
        ACTOR,
        item["id"],
        to_status="responded",
        on=TODAY.isoformat(),
        response_note="Reply sent by post",
    )
    assert responded["response_days"] == 10
