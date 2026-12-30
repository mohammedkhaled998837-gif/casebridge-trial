"""The aircon cooling-drop floor is the clinic's own choice.

No floor is assumed: registering a unit must state the smallest
cooling drop (tenths of a degree) the clinic accepts, instead of the
program judging every unit against one invented 5.0C line.
"""

import pytest

from casebridge import aircon_units
from casebridge.cli import main
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_floor_is_clinic_choice_not_invented(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="cooling_drop_floor_c_x10"):
        aircon_units.add_aircon(store, ACTOR, code="AC-0")
    # Drop by hand: return 24.0C - supply 20.0C = 4.0C = 40 tenths.
    low = aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=30)
    done = aircon_units.record_service(
        store,
        ACTOR,
        low["id"],
        serviced_by_staff_id=staff,
        outcome="pass",
        serviced_on="2026-02-01",
        supply_temp_c_x10=200,
        return_temp_c_x10=240,
    )
    assert done["latest_cooling_drop_c_x10"] == 40
    assert done["status"] == "in_use" and done["cooling_weak"] is False
    # Same measured drop, clinic floor 5.0C: a pass is refused and an
    # advisory service leaves the unit poor_cooling.
    high = aircon_units.add_aircon(store, ACTOR, code="AC-2", cooling_drop_floor_c_x10=50)
    with pytest.raises(ValidationError, match="cooling drop"):
        aircon_units.record_service(
            store,
            ACTOR,
            high["id"],
            serviced_by_staff_id=staff,
            outcome="pass",
            serviced_on="2026-02-01",
            supply_temp_c_x10=200,
            return_temp_c_x10=240,
        )
    done = aircon_units.record_service(
        store,
        ACTOR,
        high["id"],
        serviced_by_staff_id=staff,
        outcome="advisory",
        serviced_on="2026-02-01",
        supply_temp_c_x10=200,
        return_temp_c_x10=240,
    )
    assert done["status"] == "poor_cooling" and done["cooling_weak"] is True


def test_bad_floor_refused_naming_field(clinic):
    store = clinic["store"]
    for bad in (True, "cold", 2.5, -1, 701):
        with pytest.raises(ValidationError, match="cooling_drop_floor_c_x10"):
            aircon_units.add_aircon(store, ACTOR, code="AC-9", cooling_drop_floor_c_x10=bad)
    assert aircon_units.list_aircon(store) == []


def test_cli_missing_choice_refused_naming_flag(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert main(["--db", str(db), "--actor", "coordinator", "init"]) == 0
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        main(["--db", str(db), "--actor", "coordinator", *["aircon-add", "--code", "AC-1"]])
    assert excinfo.value.code == 2
    assert "--cooling-drop-floor-c-x10" in capsys.readouterr().err
