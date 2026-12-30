"""Future-dated translation delivery, check and cancel are refused.

Hand calculation: job TR-FUT is quoted 12000 cents for 1000 words.
Delivering it 17 days from today at an actual cost of 15000 must be
refused by field name and record nothing (still requested, actual 0),
because the delivery has not happened and its cost cannot move today.
Delivering today at 15000 leaves variance 15000 - 12000 = 3000 and
cost per word 15000 / 1000 = 15.0. Checking it 17 days from today
must be refused (still delivered, no checked_on); checking today by
the supervisor leaves it checked. Job TR-FUT2 quoted 6000: cancelling
17 days from today must be refused (still requested); cancelling
today leaves it cancelled. The report then totals quoted
12000 + 6000 = 18000, actual 15000, one checked, one cancelled.
A future due_on stays a plan and is accepted.
"""

from datetime import date, timedelta

import pytest

from casebridge import translation_jobs
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()
TODAY = date.today().isoformat()


def test_future_delivery_check_and_cancel_refused_by_name(clinic):
    store = clinic["store"]
    job = translation_jobs.add_job(
        store,
        ACTOR,
        code="TR-FUT",
        requested_by_staff_id=clinic["attorney"]["id"],
        source_language="en",
        target_language="ar",
        due_on=FUTURE,
        word_count=1000,
        quoted_cost_cents=12000,
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        translation_jobs.deliver_job(store, ACTOR, job["id"], on=FUTURE, actual_cost_cents=15000)
    rows = translation_jobs.list_jobs(store)
    assert rows[0]["status"] == "requested"
    assert rows[0]["actual_cost_cents"] == 0
    assert rows[0]["delivered_on"] is None

    delivered = translation_jobs.deliver_job(
        store, ACTOR, job["id"], on=TODAY, actual_cost_cents=15000
    )
    assert delivered["status"] == "delivered"
    assert delivered["variance_cents"] == 3000
    assert delivered["cost_per_word_cents"] == 15.0

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        translation_jobs.check_job(
            store, ACTOR, job["id"], checked_by_staff_id=clinic["supervisor"]["id"], on=FUTURE
        )
    rows = translation_jobs.list_jobs(store)
    assert rows[0]["status"] == "delivered"
    assert rows[0]["checked_on"] is None

    checked = translation_jobs.check_job(
        store, ACTOR, job["id"], checked_by_staff_id=clinic["supervisor"]["id"], on=TODAY
    )
    assert checked["status"] == "checked"

    other = translation_jobs.add_job(
        store,
        ACTOR,
        code="TR-FUT2",
        requested_by_staff_id=clinic["attorney"]["id"],
        source_language="en",
        target_language="ur",
        due_on=FUTURE,
        word_count=500,
        quoted_cost_cents=6000,
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        translation_jobs.cancel_job(store, ACTOR, other["id"], reason="no longer needed", on=FUTURE)
    rows = translation_jobs.list_jobs(store)
    by_code = {row["code"]: row for row in rows}
    assert by_code["TR-FUT2"]["status"] == "requested"

    cancelled = translation_jobs.cancel_job(
        store, ACTOR, other["id"], reason="no longer needed", on=TODAY
    )
    assert cancelled["status"] == "cancelled"

    report = translation_jobs.translation_report(store)
    assert report["totals"]["quoted_cost_cents"] == 18000
    assert report["totals"]["actual_cost_cents"] == 15000
    assert report["totals"]["checked"] == 1
    assert report["totals"]["cancelled"] == 1
