"""Transport report as of a past day keeps that day's vouchers.

Hand calculation: batch BUS-A bought 2026-02-01, 10 vouchers at
300 cents. One issued 2026-02-10 and redeemed 2026-03-15; a second
issued 2026-04-05. Batch BUS-B bought 2026-04-01.
- 2026-01-31: nothing bought yet, every total zero.
- 2026-02-28: 1 batch, 1 voucher outstanding worth 300, redeemed
  0, remaining 9.
- 2026-03-31: 1 batch, 1 voucher redeemed worth 300, outstanding
  0, remaining 9; the April batch and voucher are not in March.
"""

from casebridge import client_transport
from tests.conftest import ACTOR, make_person


def test_transport_report_as_of_keeps_that_days_vouchers(clinic):
    store = clinic["store"]
    batch = client_transport.add_batch(
        store,
        ACTOR,
        code="BUS-A",
        face_value_cents=300,
        quantity=10,
        purchased_on="2026-02-01",
        expires_on="2026-12-31",
    )
    first_person = make_person(store)
    second_person = make_person(store, name="Jo Kim")
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=first_person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-02-10",
    )
    client_transport.resolve_voucher(
        store, ACTOR, voucher["id"], outcome="redeemed", on="2026-03-15"
    )
    client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=second_person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-04-05",
    )
    client_transport.add_batch(
        store,
        ACTOR,
        code="BUS-B",
        face_value_cents=500,
        quantity=4,
        purchased_on="2026-04-01",
        expires_on="2026-12-31",
    )

    january = client_transport.transport_report(store, as_of="2026-01-31")
    assert january["totals"]["batches"] == 0
    assert january["totals"]["vouchers"] == 0

    february = client_transport.transport_report(store, as_of="2026-02-28")
    assert february["totals"]["batches"] == 1
    assert february["totals"]["vouchers"] == 1
    assert february["totals"]["outstanding"] == 1
    assert february["totals"]["outstanding_value_cents"] == 300
    assert february["totals"]["redeemed"] == 0
    assert february["batches"][0]["remaining"] == 9

    march = client_transport.transport_report(store, as_of="2026-03-31")
    assert march["totals"]["batches"] == 1
    assert march["totals"]["vouchers"] == 1
    assert march["totals"]["outstanding"] == 0
    assert march["totals"]["redeemed"] == 1
    assert march["totals"]["redeemed_value_cents"] == 300
    assert march["batches"][0]["remaining"] == 9

    issued_in_february = client_transport.list_vouchers(store, status="issued", as_of="2026-02-28")
    assert [v["id"] for v in issued_in_february] == [voucher["id"]]
    assert issued_in_february[0]["resolved_on"] is None
