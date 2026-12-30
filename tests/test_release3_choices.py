"""Release fixes: invented limits are clinic choices, never defaults."""

from datetime import date

import pytest
from conftest import ACTOR

from casebridge import rota, waitlist, water_safety
from casebridge.cli import main
from casebridge.errors import ValidationError

WEIGHTS = {
    "aging_points_per_day": 3,
    "aging_cap_days": 10,
    "eligibility_within_points": 5,
    "eligibility_borderline_points": 1,
    "eligibility_over_points": -7,
    "eligibility_unassessed_points": 0,
    "urgency_low_points": 10,
    "urgency_normal_points": 30,
    "urgency_high_points": 60,
    "urgency_emergency_points": 100,
}


def test_rota_period_max_is_clinic_choice(clinic):
    store = clinic["store"]
    with pytest.raises(TypeError, match="max_period_days"):
        rota.add_period(
            store, ACTOR, code="P1", title="Jan", starts_on="2026-01-01", ends_on="2026-01-31"
        )
    with pytest.raises(ValidationError, match="max_period_days=30"):
        rota.add_period(
            store,
            ACTOR,
            code="P1",
            title="Jan",
            starts_on="2026-01-01",
            ends_on="2026-01-31",
            max_period_days=30,
        )
    period = rota.add_period(
        store,
        ACTOR,
        code="P1",
        title="Jan",
        starts_on="2026-01-01",
        ends_on="2026-01-31",
        max_period_days=31,
    )
    assert period["days"] == 31
    assert not hasattr(rota, "MAX_PERIOD_DAYS")


def test_water_flush_minimum_is_clinic_choice(clinic):
    store = clinic["store"]
    outlet = water_safety.add_outlet(store, ACTOR, code="W1", kind="cold_tap")
    staff_id = clinic["attorney"]["id"]
    with pytest.raises(TypeError, match="minimum_flush_minutes"):
        water_safety.record_check(
            store, ACTOR, outlet["id"], checked_by_staff_id=staff_id, flushed_minutes=3
        )
    failed = water_safety.record_check(
        store,
        ACTOR,
        outlet["id"],
        checked_by_staff_id=staff_id,
        flushed_minutes=3,
        minimum_flush_minutes=5,
        action_detail="reflush booked",
        checked_on="2026-01-01",
    )
    assert failed["verdict"] == "fail"
    passed = water_safety.record_check(
        store,
        ACTOR,
        outlet["id"],
        checked_by_staff_id=staff_id,
        flushed_minutes=3,
        minimum_flush_minutes=3,
        checked_on="2026-01-02",
    )
    assert passed["verdict"] == "pass"
    assert not hasattr(water_safety, "MINIMUM_FLUSH_MINUTES")


def test_waitlist_weights_are_clinic_choices():
    with pytest.raises(TypeError, match="aging_points_per_day"):
        waitlist.triage_score(
            urgency="high",
            eligibility="within",
            enqueued_on=date(2026, 1, 1),
            as_of=date(2026, 1, 21),
        )
    score = waitlist.triage_score(
        urgency="high",
        eligibility="within",
        enqueued_on=date(2026, 1, 1),
        as_of=date(2026, 1, 21),
        **WEIGHTS,
    )
    # Hand: urgency 60 + aging min(20, cap 10)*3=30 + within 5 = 95.
    assert score["aging_points"] == 30
    assert score["eligibility_points"] == 5
    assert score["score"] == 95
    assert not hasattr(waitlist, "AGING_POINTS_PER_DAY")
    assert not hasattr(waitlist, "AGING_CAP_DAYS")
    assert not hasattr(waitlist, "ELIGIBILITY_POINTS")


def test_cli_missing_choices_named(capsys, tmp_path):
    db = str(tmp_path / "clinic.db")
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--db",
                db,
                "--actor",
                ACTOR,
                "rota-period-add",
                "--code",
                "P1",
                "--title",
                "Jan",
                "--starts-on",
                "2026-01-01",
                "--ends-on",
                "2026-01-31",
            ]
        )
    assert exc.value.code == 2
    assert "--max-period-days" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        main(["--db", db, "waitlist-list"])
    assert exc.value.code == 2
    assert "--aging-points-per-day" in capsys.readouterr().err
