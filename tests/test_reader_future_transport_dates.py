"""Reader defect (money-seven case 3): transport voucher movements
that already happened cannot be dated tomorrow.

Hand check: a batch of 4 vouchers at 3.75 each is 1500 cents of
prepaid value. Issuing one today leaves 3 remaining and 375 cents
outstanding; redeeming it today records 375 cents redeemed. A
purchase, issue, redemption, expiry sweep or batch closure dated
17 days after today must be refused by field name with nothing
recorded, while the batch expiry date itself is a plan and stays
legal in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import client_transport
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def test_future_transport_movements_refused_by_name(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="purchased_on cannot be in the future"):
        client_transport.add_batch(
            store,
            ACTOR,
            code="BUS-FUTURE",
            face_value_cents=375,
            quantity=4,
            purchased_on=FUTURE,
            expires_on=(TODAY + timedelta(days=30)).isoformat(),
        )
    count = store.conn.execute("SELECT COUNT(*) AS n FROM transport_batches").fetchone()["n"]
    assert count == 0

    batch = client_transport.add_batch(
        store,
        ACTOR,
        code="BUS-TODAY",
        face_value_cents=375,
        quantity=4,
        purchased_on=(TODAY - timedelta(days=2)).isoformat(),
        expires_on=(TODAY + timedelta(days=7)).isoformat(),
    )
    person = make_person(store)
    with pytest.raises(ValidationError, match="issued_on cannot be in the future"):
        client_transport.issue_voucher(
            store,
            ACTOR,
            batch_id=batch["id"],
            person_id=person["id"],
            issued_by_staff_id=clinic["attorney"]["id"],
            issued_on=FUTURE,
        )
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on=TODAY.isoformat(),
    )
    detail = client_transport.batch_detail(store.conn, batch["id"])
    assert detail["remaining"] == 3
    assert detail["outstanding_value_cents"] == 375

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        client_transport.resolve_voucher(store, ACTOR, voucher["id"], outcome="redeemed", on=FUTURE)
    with pytest.raises(ValidationError, match="as_of cannot be in the future"):
        client_transport.expire_vouchers(store, ACTOR, as_of=FUTURE)
    detail = client_transport.batch_detail(store.conn, batch["id"])
    assert detail["outstanding"] == 1
    assert detail["redeemed_value_cents"] == 0

    resolved = client_transport.resolve_voucher(
        store, ACTOR, voucher["id"], outcome="redeemed", on=TODAY.isoformat()
    )
    assert resolved["status"] == "redeemed"
    detail = client_transport.batch_detail(store.conn, batch["id"])
    assert detail["redeemed_value_cents"] == 375

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        client_transport.close_batch(store, ACTOR, batch["id"], on=FUTURE)
    assert client_transport.batch_detail(store.conn, batch["id"])["status"] == "active"
    closed = client_transport.close_batch(store, ACTOR, batch["id"], on=TODAY.isoformat())
    assert closed["status"] == "closed"
