"""Travel report as of a past day keeps that day's money.

Hand calculation: a March journey of 40 km at 45 cents plus 600
other costs totals 2400 cents. It was submitted 2026-03-12,
approved 2026-04-05 and paid 2026-04-20, so on 2026-03-31 it
was submitted awaiting a decision for 19 days (decision target
10, so overdue), with nothing paid and nothing awaiting payment.
An April journey costing 1000 had not happened in March and is
not in the March report at all. On 2026-04-30 the March claim
is paid 2400 and the April claim is a 1000 draft.
"""

from casebridge import travel
from tests.conftest import ACTOR


def test_travel_report_as_of_past_day_keeps_that_month(clinic):
    store = clinic["store"]
    march = travel.add_claim(
        store,
        ACTOR,
        reference="TRV-ASOF-M",
        staff_id=clinic["attorney"]["id"],
        purpose="Court duty",
        travelled_on="2026-03-10",
        mode="car",
        distance_km=40,
        rate_cents_per_km=45,
        other_costs_cents=600,
    )
    travel.submit_claim(store, ACTOR, march["id"], on="2026-03-12")
    travel.decide_claim(
        store,
        ACTOR,
        march["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-04-05",
    )
    travel.pay_claim(store, ACTOR, march["id"], on="2026-04-20")
    travel.add_claim(
        store,
        ACTOR,
        reference="TRV-ASOF-A",
        staff_id=clinic["attorney"]["id"],
        purpose="Training",
        travelled_on="2026-04-02",
        mode="public_transport",
        other_costs_cents=1000,
    )

    report = travel.travel_report(
        store, as_of="2026-03-31", decision_target_days=10, payment_target_days=10
    )
    assert report["by_status"] == {"submitted": {"claims": 1, "total_cents": 2400}}
    assert report["totals"]["claims"] == 1
    assert report["totals"]["awaiting_decision_cents"] == 2400
    assert report["totals"]["awaiting_payment_cents"] == 0
    assert report["totals"]["paid_cents"] == 0
    assert report["totals"]["decision_overdue"] == 1
    waiting = report["awaiting_decision"][0]
    assert waiting["awaiting_decision_days"] == 19
    assert waiting["decided_on"] is None
    assert waiting["paid_on"] is None
    assert waiting["approver_name"] is None

    listed = travel.list_claims(store, status="submitted", as_of="2026-03-31")
    assert [claim["reference"] for claim in listed] == ["TRV-ASOF-M"]
    assert travel.list_claims(store, status="paid", as_of="2026-03-31") == []

    april = travel.travel_report(
        store, as_of="2026-04-30", decision_target_days=10, payment_target_days=10
    )
    assert april["by_status"] == {
        "draft": {"claims": 1, "total_cents": 1000},
        "paid": {"claims": 1, "total_cents": 2400},
    }
    assert april["totals"]["paid_cents"] == 2400
