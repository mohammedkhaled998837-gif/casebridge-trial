"""Reader: air readings and calibrations cannot be future-dated.

Hand calculation: a monitor last calibrated 400 days ago on a
365-day interval fell due 35 days ago, so it is overdue today.
Today's 1400ppm reading is poor (over 1000, up to the 1500 action
threshold), so the report lists one poor-air monitor. A good
600ppm reading dated 17 days ahead must not become the latest
reading and hide today's poor air, and a calibration dated 17
days ahead must not clear the overdue flag today. Calibrating
today sets the next due date to today + 365 days.
"""

from datetime import date, timedelta

import pytest

from casebridge import air_quality
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_air_reading_and_calibration_are_refused_by_name(clinic, uk_limits):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="last_calibrated_on cannot be in the future"):
        air_quality.add_monitor(store, ACTOR, code="AIR-FUT", last_calibrated_on=future)
    assert air_quality.list_monitors(store) == []

    monitor = air_quality.add_monitor(
        store, ACTOR, code="AIR-1", last_calibrated_on=(today - timedelta(days=400)).isoformat()
    )
    assert monitor["calibration_overdue"] is True
    assert monitor["calibration_due_on"] == (today - timedelta(days=35)).isoformat()

    reading = air_quality.record_reading(
        store,
        ACTOR,
        monitor["id"],
        recorded_by_staff_id=staff,
        co2_ppm=1400,
        recorded_on=today.isoformat(),
        ventilation_action="opened windows",
    )
    assert reading["band"] == "poor"
    assert reading["latest_band"] == "poor"
    assert reading["latest_co2_ppm"] == 1400

    with pytest.raises(ValidationError, match="recorded_on cannot be in the future"):
        air_quality.record_reading(
            store, ACTOR, monitor["id"], recorded_by_staff_id=staff, co2_ppm=600, recorded_on=future
        )
    report = air_quality.air_report(store)
    assert len(report["poor_air"]) == 1
    assert report["monitors"][0]["readings"] == 1
    assert report["monitors"][0]["latest_co2_ppm"] == 1400

    with pytest.raises(ValidationError, match="calibrated_on cannot be in the future"):
        air_quality.calibrate(store, ACTOR, monitor["id"], calibrated_on=future)
    still = air_quality.list_monitors(store)[0]
    assert still["calibration_overdue"] is True
    assert still["calibration_due_on"] == (today - timedelta(days=35)).isoformat()

    calibrated = air_quality.calibrate(store, ACTOR, monitor["id"], calibrated_on=today.isoformat())
    assert calibrated["calibration_overdue"] is False
    assert calibrated["calibration_due_on"] == (today + timedelta(days=365)).isoformat()
