"""The automatic-door closing-force ceiling is the clinic's choice.

No ceiling is assumed: registering a door must state the largest
closing force (newtons) the clinic accepts, instead of the program
judging every door against one invented 150N line.
"""

import pytest

from casebridge import automatic_doors
from casebridge.cli import main
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_ceiling_is_clinic_choice_not_invented(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="closing_force_ceiling_n"):
        automatic_doors.add_door(store, ACTOR, code="DO-0")
    # Measured force 120N by hand: under a 150N ceiling the door
    # passes and stays in use; over a 100N ceiling it does not.
    roomy = automatic_doors.add_door(store, ACTOR, code="DO-1", closing_force_ceiling_n=150)
    done = automatic_doors.record_check(
        store,
        ACTOR,
        roomy["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-02-01",
        closing_force_n=120,
    )
    assert done["status"] == "in_use" and done["force_high"] is False
    strict = automatic_doors.add_door(store, ACTOR, code="DO-2", closing_force_ceiling_n=100)
    with pytest.raises(ValidationError, match="closing force"):
        automatic_doors.record_check(
            store,
            ACTOR,
            strict["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-02-01",
            closing_force_n=120,
        )
    done = automatic_doors.record_check(
        store,
        ACTOR,
        strict["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-02-01",
        closing_force_n=120,
    )
    assert done["status"] == "out_of_service" and done["force_high"] is True
    report = automatic_doors.door_report(store, as_of="2026-02-02")
    assert report["doors_in_use"] == 1  # only DO-1, counted by hand


def test_bad_ceiling_refused_naming_field(clinic):
    store = clinic["store"]
    for bad in (True, "heavy", 2.5, -1, 2001):
        with pytest.raises(ValidationError, match="closing_force_ceiling_n"):
            automatic_doors.add_door(store, ACTOR, code="DO-9", closing_force_ceiling_n=bad)
    assert automatic_doors.list_doors(store) == []


def test_cli_missing_choice_refused_naming_flag(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert main(["--db", str(db), "--actor", "coordinator", "init"]) == 0
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        main(["--db", str(db), "--actor", "coordinator", *["auto-door-add", "--code", "DO-1"]])
    assert excinfo.value.code == 2
    assert "--closing-force-ceiling-n" in capsys.readouterr().err
