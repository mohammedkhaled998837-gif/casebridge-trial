"""Money-seven case 3: disbursement steps that already happened.

Hand totals: a 120.00 disbursement incurred 2026-01-10, approved
2026-01-12 and paid 2026-01-15 leaves outstanding 12000. Writing it
off tomorrow must be refused and leave status paid with outstanding
12000; writing it off today closes it with outstanding 0. A cost
incurred tomorrow and an approval dated tomorrow are likewise
refused by name and record nothing.
"""

from datetime import date, timedelta

import pytest

from casebridge import disbursements
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_disbursement_steps_refused(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    with pytest.raises(ValidationError, match="incurred_on cannot be in the future"):
        disbursements.request_disbursement(
            store,
            ACTOR,
            matter_id=matter["id"],
            description="Court filing fee",
            amount_cents=12_000,
            requested_by_staff_id=clinic["attorney"]["id"],
            category="court_fee",
            incurred_on=FUTURE,
        )
    assert disbursements.list_disbursements(store, matter_id=matter["id"]) == []

    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court filing fee",
        amount_cents=12_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-01-10",
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        disbursements.decide_disbursement(
            store,
            ACTOR,
            item["id"],
            decision="approved",
            decided_by_staff_id=clinic["supervisor"]["id"],
            choices=CHOICES,
            on=FUTURE,
        )
    assert disbursements.list_disbursements(store, matter_id=matter["id"])[0]["status"] == (
        "requested"
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    paid = disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-15")
    assert paid["outstanding_cents"] == 12_000
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        disbursements.write_off_disbursement(
            store,
            ACTOR,
            item["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            reason="Unrecoverable",
            on=FUTURE,
        )
    listed = disbursements.list_disbursements(store, matter_id=matter["id"])[0]
    assert listed["status"] == "paid"
    assert listed["outstanding_cents"] == 12_000
    closed = disbursements.write_off_disbursement(
        store,
        ACTOR,
        item["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        reason="Unrecoverable",
        on=date.today().isoformat(),
    )
    assert closed["status"] == "written_off"
    assert closed["outstanding_cents"] == 0
