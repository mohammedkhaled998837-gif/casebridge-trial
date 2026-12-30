"""Defects slice 1: cross-part mismatches found by hand, not new choices."""

import pytest

from casebridge import rota
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def test_clone_period_respects_clinic_period_and_shift_limits(clinic):
    store = clinic["store"]
    period = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="JAN26",
        title="January",
        starts_on="2026-01-05",
        ends_on="2026-01-06",
    )
    rota.add_shift(
        store,
        ACTOR,
        max_shift_minutes=960,
        period_id=period["id"],
        staff_id=clinic["attorney"]["id"],
        shift_date="2026-01-05",
        start_minute=540,
        end_minute=1020,
    )
    # 2-day period, 480-minute shift. Tighter clinic limits refuse.
    with pytest.raises(RuleError, match="max_period_days=1"):
        rota.clone_period(
            store,
            ACTOR,
            period["id"],
            max_period_days=1,
            max_shift_minutes=960,
            code="FEB26",
            starts_on="2026-02-02",
        )
    with pytest.raises(RuleError, match="max_shift_minutes=400"):
        rota.clone_period(
            store,
            ACTOR,
            period["id"],
            max_period_days=92,
            max_shift_minutes=400,
            code="FEB26",
            starts_on="2026-02-02",
        )
    clone = rota.clone_period(
        store,
        ACTOR,
        period["id"],
        max_period_days=92,
        max_shift_minutes=960,
        code="FEB26",
        starts_on="2026-02-02",
    )
    assert clone["ends_on"] == "2026-02-03"


def test_clone_period_cli_missing_limits_refused_by_name(tmp_path, capsys):
    from casebridge.cli import main

    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--db",
                str(tmp_path / "c.db"),
                "--actor",
                "Sue Park",
                "rota-period-clone",
                "1",
                "--code",
                "FEB26",
                "--starts-on",
                "2026-02-02",
            ]
        )
    assert excinfo.value.code == 2
    assert "--max-period-days" in capsys.readouterr().err
