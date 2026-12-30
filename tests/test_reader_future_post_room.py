"""Reader defect (money-seven case 3): post-room movements dated tomorrow.

Hand calculation: a 500-cent franking top-up dated 17 days ahead must
not raise today's balance from 0. A top-up of 500 on 2026-12-01 does.
Sending franked postage of 150 dated 17 days ahead must not deduct
today; sending it on 2026-12-02 leaves 500 - 150 = 350. A delivered
outcome dated 17 days ahead must not close the dispatch today;
recording it on 2026-12-04 does. The expected delivery date is a
plan and may stay in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import post_room
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_post_room_movements_refused_by_name(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="topped_up_on cannot be in the future"):
        post_room.top_up_franking(
            store, ACTOR, topped_up_by_staff_id=staff, amount_cents=500, topped_up_on=future
        )
    assert post_room.post_report(store)["franking_balance_cents"] == 0

    top = post_room.top_up_franking(
        store, ACTOR, topped_up_by_staff_id=staff, amount_cents=500, topped_up_on="2026-12-01"
    )
    assert top["balance_cents"] == 500

    dispatch = post_room.prepare_dispatch(
        store,
        ACTOR,
        code="M-FUTURE",
        prepared_by_staff_id=staff,
        service="franked",
        postage_cents=150,
        expected_delivery_on=(date.today() + timedelta(days=20)).isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        post_room.send_dispatch(store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on=future)
    report = post_room.post_report(store)
    assert report["franking_balance_cents"] == 500
    assert report["totals"]["prepared"] == 1

    sent = post_room.send_dispatch(
        store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on="2026-12-02"
    )
    assert sent["status"] == "sent"
    assert post_room.post_report(store)["franking_balance_cents"] == 350

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        post_room.record_outcome(store, ACTOR, dispatch["id"], outcome="delivered", on=future)
    assert post_room.post_report(store)["totals"]["sent"] == 1

    delivered = post_room.record_outcome(
        store, ACTOR, dispatch["id"], outcome="delivered", on="2026-12-04"
    )
    assert delivered["status"] == "delivered"
    assert delivered["delivered_on"] == "2026-12-04"
