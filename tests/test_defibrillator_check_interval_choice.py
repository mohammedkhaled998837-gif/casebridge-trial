"""The defibrillator check interval is the clinic's own choice.

No interval is assumed: registering a unit must state how many days
may pass between readiness checks, instead of the program judging
every unit against one invented 30-day line.
"""

import pytest

from casebridge import defibrillators
from casebridge.cli import main
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

EXPIRY = {"pads_expire_on": "2027-06-01", "battery_expire_on": "2027-06-01"}


def test_interval_is_clinic_choice_not_invented(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="check_interval_days"):
        defibrillators.add_defibrillator(store, ACTOR, code="AED-0", **EXPIRY)
    # By hand: checked 2026-01-01, +10 days = due 2026-01-11;
    # +60 days = due 2026-03-02 (31 Jan days, 28 Feb days in 2026).
    often = defibrillators.add_defibrillator(
        store, ACTOR, code="AED-1", check_interval_days=10, **EXPIRY
    )
    done = defibrillators.record_check(
        store,
        ACTOR,
        often["id"],
        checked_by_staff_id=staff,
        self_test="pass",
        checked_on="2026-01-01",
    )
    assert done["next_check_due_on"] == "2026-01-11"
    rare = defibrillators.add_defibrillator(
        store, ACTOR, code="AED-2", check_interval_days=60, **EXPIRY
    )
    done = defibrillators.record_check(
        store,
        ACTOR,
        rare["id"],
        checked_by_staff_id=staff,
        self_test="pass",
        checked_on="2026-01-01",
    )
    assert done["next_check_due_on"] == "2026-03-02"
    # On 2026-02-01 only AED-1 is check-overdue, counted by hand.
    report = defibrillators.defibrillator_report(store, as_of="2026-02-01")
    assert [e["code"] for e in report["check_overdue"]] == ["AED-1"]


def test_bad_interval_refused_naming_field(clinic):
    store = clinic["store"]
    for bad in (True, "monthly", 2.5, 0, 731):
        with pytest.raises(ValidationError, match="check_interval_days"):
            defibrillators.add_defibrillator(
                store, ACTOR, code="AED-9", check_interval_days=bad, **EXPIRY
            )
    assert defibrillators.list_defibrillators(store) == []


def test_cli_missing_choice_refused_naming_flag(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert main(["--db", str(db), "--actor", "coordinator", "init"]) == 0
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        main(["--db", str(db), "--actor", "coordinator", *["defibrillator-add", "--code", "AED-1"]])
    assert excinfo.value.code == 2
    assert "--check-interval-days" in capsys.readouterr().err
