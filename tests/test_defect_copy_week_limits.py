"""Defects slice 1: cross-part mismatches found by hand, not new choices."""

import pytest

from casebridge import timesheets
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def test_copy_week_respects_clinic_day_and_week_limits(clinic):
    store = clinic["store"]
    staff_id = clinic["attorney"]["id"]
    first = timesheets.create_timesheet(
        store,
        ACTOR,
        max_week_minutes=4800,
        staff_id=staff_id,
        week_start_on="2026-01-05",
        contracted_minutes=2250,
    )
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=first["id"],
        work_date="2026-01-05",
        minutes=480,
    )
    second = timesheets.create_timesheet(
        store,
        ACTOR,
        max_week_minutes=4800,
        staff_id=staff_id,
        week_start_on="2026-01-12",
        contracted_minutes=2250,
    )
    # Clinic lowered its day limit to 400: copying a 480-minute day in
    # must be refused naming the limit, and nothing lands.
    with pytest.raises(RuleError, match="max_day_minutes=400"):
        timesheets.copy_week(
            store,
            ACTOR,
            max_day_minutes=400,
            max_week_minutes=4800,
            timesheet_id=second["id"],
            source_timesheet_id=first["id"],
        )
    assert timesheets.timesheet_detail(store.conn, second["id"])["total_minutes"] == 0
    copied = timesheets.copy_week(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=second["id"],
        source_timesheet_id=first["id"],
    )
    assert copied["total_minutes"] == 480


def test_copy_week_cli_missing_limits_refused_by_name(tmp_path, capsys):
    from casebridge.cli import main

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--db",
                str(tmp_path / "c.db"),
                "--actor",
                "Sue Park",
                "timesheet-copy-week",
                "--timesheet-id",
                "2",
                "--source-timesheet-id",
                "1",
            ]
        )
    assert excinfo.value.code == 2
    assert "--max-day-minutes" in capsys.readouterr().err
