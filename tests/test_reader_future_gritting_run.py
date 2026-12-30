"""A gritting run that already happened cannot be dated tomorrow.

Hand calculation: a store holding 200kg. A run 17 days ahead using
60kg must be refused naming run_on, leaving stock at 200kg and zero
runs recorded -- the salt cannot leave the store today for a run
that has not happened. The same run today records once and leaves
200 - 60 = 140kg.
"""

from datetime import date, timedelta

import pytest

from casebridge import gritting
from casebridge.errors import ValidationError

ACTOR = "coordinator"


def test_future_gritting_run_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    s = gritting.add_store(store, ACTOR, code="salt-1", capacity_kg=500, stock_kg=200)
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="run_on cannot be in the future"):
        gritting.record_run(
            store,
            ACTOR,
            s["id"],
            run_by_staff_id=staff,
            salt_used_kg=60,
            gritting_threshold_c_x10=30,
            forecast_min_c_x10=0,
            run_on=future,
        )
    detail = gritting.store_detail(store.conn, s["id"])
    assert detail["stock_kg"] == 200
    assert detail["runs"] == 0
    run = gritting.record_run(
        store,
        ACTOR,
        s["id"],
        run_by_staff_id=staff,
        salt_used_kg=60,
        gritting_threshold_c_x10=30,
        forecast_min_c_x10=0,
        run_on=date.today().isoformat(),
    )
    assert run["stock_kg"] == 140
    assert run["runs"] == 1
