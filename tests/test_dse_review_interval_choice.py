"""The DSE review interval is the clinic's own choice.

No interval is assumed: an assessment must state how many days pass
before its review is due, instead of the program giving every
workstation one invented 365-day line.
"""

import pytest

from casebridge import dse
from casebridge.cli import main
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_interval_is_clinic_choice_not_invented(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    with pytest.raises(TypeError, match="review_interval_days"):
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=attorney,
            assessed_by_staff_id=supervisor,
            assessed_on="2026-01-01",
        )
    # By hand: 2026-01-01 + 90 days = 2026-04-01
    # (31 Jan + 28 Feb + 31 Mar = 90); +365 days = 2027-01-01.
    soon = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2026-01-01",
        review_interval_days=90,
    )
    assert soon["review_due_on"] == "2026-04-01"
    yearly = dse.add_assessment(
        store,
        ACTOR,
        staff_id=supervisor,
        assessed_by_staff_id=attorney,
        assessed_on="2026-01-01",
        review_interval_days=365,
    )
    assert yearly["review_due_on"] == "2027-01-01"
    # On 2026-05-01 only the 90-day review is overdue, by hand.
    report = dse.dse_report(store, as_of="2026-05-01")
    assert report["totals"]["review_overdue"] == 1
    assert report["review_overdue"][0]["staff_id"] == attorney


def test_bad_interval_refused_naming_field(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    for bad in (True, "yearly", 2.5, 0, 3651):
        with pytest.raises(ValidationError, match="review_interval_days"):
            dse.add_assessment(
                store,
                ACTOR,
                staff_id=attorney,
                assessed_by_staff_id=supervisor,
                assessed_on="2026-01-01",
                review_interval_days=bad,
            )
    assert dse.list_assessments(store) == []


def test_cli_missing_choice_refused_naming_flag(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert main(["--db", str(db), "--actor", "coordinator", "init"]) == 0
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--db",
                str(db),
                "--actor",
                "coordinator",
                *["dse-assessment-add", "--staff-id", "1", "--assessed-by-staff-id", "2"],
            ]
        )
    assert excinfo.value.code == 2
    assert "--review-interval-days" in capsys.readouterr().err
