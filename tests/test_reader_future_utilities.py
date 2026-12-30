"""Reader: utility readings, bill periods and outcomes cannot be future-dated.

Hand calculation: a 30-day bill for 200 units at 25 cents per unit
plus 50 cents standing charge per day is expected to cost
200 * 25 + 30 * 50 = 6500 cents. A billed cost of 7000 cents is
therefore a 500-cent variance. A period ending today has elapsed;
a period ending tomorrow charges for a day that has not happened.
"""

from datetime import date, timedelta

import pytest

from casebridge import utilities
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_utility_movements_are_refused_by_name(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    today = date.today()
    future = today + timedelta(days=17)
    meter = utilities.add_meter(
        store, ACTOR, code="ELEC-FUTURE", tariff_cents_per_unit=25, standing_charge_cents_per_day=50
    )

    with pytest.raises(ValidationError, match="read_on cannot be in the future"):
        utilities.record_reading(
            store,
            ACTOR,
            meter["id"],
            recorded_by_staff_id=staff,
            reading_value=1200,
            read_on=future.isoformat(),
        )
    assert utilities.list_meters(store)[0]["readings"] == 0

    with pytest.raises(ValidationError, match="period_end cannot be in the future"):
        utilities.add_bill(
            store,
            ACTOR,
            meter["id"],
            period_start=(today + timedelta(days=1)).isoformat(),
            period_end=(today + timedelta(days=30)).isoformat(),
            billed_units=200,
            billed_cost_cents=7000,
        )
    assert utilities.utilities_report(store)["totals"]["bills"] == 0

    bill = utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start=(today - timedelta(days=29)).isoformat(),
        period_end=today.isoformat(),
        billed_units=200,
        billed_cost_cents=7000,
        due_on=(today + timedelta(days=14)).isoformat(),
    )
    assert bill["period_days"] == 30
    assert bill["expected_cost_cents"] == 6500
    assert bill["variance_cents"] == 500
    assert bill["status"] == "unpaid"

    for outcome, note in (("paid", ""), ("disputed", "check the estimate")):
        with pytest.raises(ValidationError, match="on cannot be in the future"):
            utilities.record_bill_outcome(
                store, ACTOR, bill["id"], outcome=outcome, on=future.isoformat(), note=note
            )
        current = utilities.list_bills(store)[0]
        assert current["status"] == "unpaid"
        assert current["paid_on"] is None

    paid = utilities.record_bill_outcome(
        store, ACTOR, bill["id"], outcome="paid", on=today.isoformat()
    )
    assert paid["status"] == "paid"
    assert paid["paid_on"] == today.isoformat()
    totals = utilities.utilities_report(store)["totals"]
    assert totals["unpaid_bills"] == 0
    assert totals["billed_cost_cents"] == 7000
    assert totals["variance_cents"] == 500
