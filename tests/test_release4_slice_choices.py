"""Slice-4 equipment thresholds are clinic choices stated per unit."""

import pytest

from casebridge import aircon_units, automatic_doors, solar_arrays, ups_units
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_aircon_floor_is_clinic_choice(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="cooling_drop_floor_c_x10"):
        aircon_units.add_aircon(store, ACTOR, code="AC-X")
    unit = aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=80)
    # Hand: drop 240-180=60 < clinic floor 80, so poor cooling
    # (the old invented floor 50 would have passed it).
    done = aircon_units.record_service(
        store,
        ACTOR,
        unit["id"],
        serviced_by_staff_id=staff,
        outcome="advisory",
        supply_temp_c_x10=180,
        return_temp_c_x10=240,
        serviced_on="2026-01-05",
    )
    assert done["status"] == "poor_cooling"
    assert done["cooling_weak"] is True


def test_door_ceiling_is_clinic_choice(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="closing_force_ceiling_n"):
        automatic_doors.add_door(store, ACTOR, code="DO-X")
    door = automatic_doors.add_door(store, ACTOR, code="DO-1", closing_force_ceiling_n=200)
    # Hand: 180 <= clinic ceiling 200 passes (old invented 150 refused).
    done = automatic_doors.record_check(
        store,
        ACTOR,
        door["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        closing_force_n=180,
        checked_on="2026-01-05",
    )
    assert done["status"] == "in_use"
    assert done["force_high"] is False


def test_solar_ratios_are_clinic_choices(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="fault_ratio_pct"):
        solar_arrays.add_array(store, ACTOR, code="PV-X")
    array = solar_arrays.add_array(
        store, ACTOR, code="PV-1", fault_ratio_pct=70, underperforming_ratio_pct=90
    )
    # Hand: 60/100=60% < clinic fault 70 (old invented 50/80: underperforming).
    done = solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=staff,
        generation_kwh_x10=600,
        expected_kwh_x10=1000,
        recorded_on="2026-01-05",
        findings_detail="inverter alarm",
    )
    assert done["latest_verdict"] == "fault"
    assert done["status"] == "fault"


def test_ups_floor_is_clinic_choice(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="battery_health_floor_pct"):
        ups_units.add_ups(store, ACTOR, code="UP-X")
    unit = ups_units.add_ups(store, ACTOR, code="UP-1", battery_health_floor_pct=60)
    # Hand: health 65 >= clinic floor 60 passes (old invented 70 refused).
    done = ups_units.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        battery_health_pct=65,
        runtime_min=30,
        tested_on="2026-01-05",
    )
    assert done["status"] == "ready"
    assert done["battery_weak"] is False
