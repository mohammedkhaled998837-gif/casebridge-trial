"""The gritting temperature threshold is the clinic's own choice.

No threshold is assumed: a run must state the forecast temperature at
or below which the clinic expects gritting, instead of the program
judging every clinic against one invented 3.0C line.
"""

import pytest

from casebridge import gritting
from casebridge.errors import ValidationError

ACTOR = "coordinator"


def test_threshold_is_clinic_choice_not_invented(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    s = gritting.add_store(store, ACTOR, code="salt-1", capacity_kg=500, stock_kg=200)
    # Forecast 2.0C: under the old invented 3.0C line this was
    # "expected"; a clinic whose own threshold is 1.0C says otherwise.
    run = gritting.record_run(
        store,
        ACTOR,
        s["id"],
        run_by_staff_id=staff,
        salt_used_kg=10,
        forecast_min_c_x10=20,
        gritting_threshold_c_x10=10,
        run_on="2026-01-05",
    )
    assert run["gritting_expected"] is False
    assert run["gritting_threshold_c"] == 1.0
    # Same forecast, clinic threshold 3.0C: expected, stock 200-10-10.
    run = gritting.record_run(
        store,
        ACTOR,
        s["id"],
        run_by_staff_id=staff,
        salt_used_kg=10,
        forecast_min_c_x10=20,
        gritting_threshold_c_x10=30,
        run_on="2026-01-06",
    )
    assert run["gritting_expected"] is True
    assert run["stock_kg"] == 180


def test_bad_threshold_refused_naming_field(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    s = gritting.add_store(store, ACTOR, code="salt-1", capacity_kg=500, stock_kg=200)
    for bad in (True, "cold", 2.5, 301, -301):
        with pytest.raises(ValidationError, match="gritting_threshold_c_x10"):
            gritting.record_run(
                store,
                ACTOR,
                s["id"],
                run_by_staff_id=staff,
                salt_used_kg=10,
                gritting_threshold_c_x10=bad,
            )
    assert gritting.store_detail(store.conn, s["id"])["stock_kg"] == 200
