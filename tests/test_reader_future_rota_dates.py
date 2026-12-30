"""Future-dated rota publishing, swap decision and closing are refused.

Hand calculation: a two-day period (two days ago and yesterday) with
one 09:00-17:00 shift each day is 2 x 480 = 960 shift minutes, and
required cover of 1 per day leaves 0 gap days. Publishing, approving
a swap, or closing dated 17 days ahead must record nothing: the
period stays draft, the shift keeps its holder, and no shift is
completed. The same steps today record once: published today, the
swap moves the first shift to the paralegal, and closing today
completes both shifts. A period planned ahead and cancelling it
stay legitimate plans.
"""

from datetime import date, timedelta

import pytest

from casebridge import intakes, rota
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def _period_with_shifts(clinic):
    store = clinic["store"]
    period = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="DUTY1",
        title="Duty",
        starts_on=(TODAY - timedelta(days=2)).isoformat(),
        ends_on=(TODAY - timedelta(days=1)).isoformat(),
        required_per_day=1,
    )
    shifts = [
        rota.add_shift(
            store,
            ACTOR,
            max_shift_minutes=960,
            period_id=period["id"],
            staff_id=clinic["attorney"]["id"],
            shift_date=(TODAY - timedelta(days=offset)).isoformat(),
            start_minute=540,
            end_minute=1020,
        )
        for offset in (2, 1)
    ]
    assert [shift["duration_minutes"] for shift in shifts] == [480, 480]
    # Gap days are read after the shifts exist: the period as
    # created, before any shift, correctly had both days uncovered.
    assert rota.list_periods(store)[0]["gap_days"] == 0
    return period, shifts


def test_future_rota_steps_refused_by_name(clinic):
    store = clinic["store"]
    period, shifts = _period_with_shifts(clinic)
    paralegal = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        rota.transition_period(store, ACTOR, period["id"], to_status="published", on=FUTURE)
    row = rota.list_periods(store)[0]
    assert row["status"] == "draft"
    assert row["published_on"] is None

    published = rota.transition_period(
        store, ACTOR, period["id"], to_status="published", on=TODAY.isoformat()
    )
    assert published["status"] == "published"
    assert published["published_on"] == TODAY.isoformat()

    swap = rota.request_swap(store, ACTOR, shift_id=shifts[0]["id"], to_staff_id=paralegal["id"])
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        rota.decide_swap(
            store,
            ACTOR,
            swap["id"],
            decision="approved",
            decided_by_staff_id=clinic["supervisor"]["id"],
            on=FUTURE,
        )
    held = rota.list_shifts(store, period_id=period["id"])
    assert [shift["staff_id"] for shift in held] == [clinic["attorney"]["id"]] * 2
    assert [shift["status"] for shift in held] == ["assigned", "assigned"]

    decided = rota.decide_swap(
        store,
        ACTOR,
        swap["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on=TODAY.isoformat(),
    )
    assert decided["status"] == "approved"
    assert decided["decided_on"] == TODAY.isoformat()
    assert decided["shift"]["staff_id"] == paralegal["id"]

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        rota.transition_period(store, ACTOR, period["id"], to_status="closed", on=FUTURE)
    row = rota.list_periods(store)[0]
    assert row["status"] == "published"
    assert row["closed_on"] is None
    assert [shift["status"] for shift in rota.list_shifts(store, period_id=period["id"])] == [
        "assigned",
        "assigned",
    ]

    closed = rota.transition_period(
        store, ACTOR, period["id"], to_status="closed", on=TODAY.isoformat()
    )
    assert closed["status"] == "closed"
    assert closed["closed_on"] == TODAY.isoformat()
    assert [shift["status"] for shift in rota.list_shifts(store, period_id=period["id"])] == [
        "completed",
        "completed",
    ]

    planned = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="DUTY2",
        title="Next duty",
        starts_on=(TODAY + timedelta(days=30)).isoformat(),
        ends_on=(TODAY + timedelta(days=31)).isoformat(),
        required_per_day=1,
    )
    cancelled = rota.transition_period(
        store, ACTOR, planned["id"], to_status="cancelled", note="clinic closed"
    )
    assert cancelled["status"] == "cancelled"
