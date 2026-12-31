"""A safety check or drill is something that happened.

Hand check: today is T. A fire check, a fire drill and a first-aid
check dated T+30 claim compliance work was done next month; each is
refused by its field name and nothing is recorded, while the same
check dated today still records and moves last_checked_on to T.
"""

from datetime import date, timedelta

import pytest

from casebridge import fire_safety, first_aid, validation
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _pin_equipment_day(monkeypatch, day):
    """Pin the equipment engine's today to the scenario day."""
    from datetime import date

    from casebridge import equipment_engine

    class _FixedDate(date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(day)

    monkeypatch.setattr(equipment_engine, "date", _FixedDate)


def test_future_safety_checks_and_drill_refused_by_name(clinic, monkeypatch):
    scenario_day = date(2026, 1, 10)
    monkeypatch.setattr(validation, "today", lambda: scenario_day)
    _pin_equipment_day(monkeypatch, scenario_day.isoformat())
    store, staff = clinic["store"], clinic["attorney"]["id"]
    future = (scenario_day + timedelta(days=30)).isoformat()
    extinguisher = fire_safety.add_equipment(
        store,
        ACTOR,
        code="ext-9",
        location_detail="hall",
        installed_on="2026-01-01",
        service_due_on="2027-06-01",
        check_interval_days=30,
    )
    with pytest.raises(ValidationError, match="checked_on cannot be in the future"):
        fire_safety.record_check(
            store,
            ACTOR,
            extinguisher["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on=future,
        )
    with pytest.raises(ValidationError, match="held_on cannot be in the future"):
        fire_safety.record_drill(
            store, ACTOR, conducted_by_staff_id=staff, held_on=future, participants=12
        )
    kit = first_aid.add_equipment(store, ACTOR, code="KIT-9", kind="kit", check_interval_days=30)
    with pytest.raises(ValidationError, match="checked_on cannot be in the future"):
        first_aid.record_check(
            store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass", checked_on=future
        )
    checked = fire_safety.record_check(
        store,
        ACTOR,
        extinguisher["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on=scenario_day.isoformat(),
    )
    assert checked["last_checked_on"] == scenario_day.isoformat()
    assert checked["ready"] is True
