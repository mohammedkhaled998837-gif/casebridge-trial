"""Future-dated fire equipment installation and drill closure.

Hand calculation: equipment installed 17 days ahead with service due
47 days ahead is a happened fact dated in the future, so it refuses
and zero equipment is recorded; installed today with the same future
service due date (a plan) records once. A drill held 10 days ago with
issues and a follow-up due 3 days ago is open with 1 overdue follow-up
in today's report; closing it 17 days ahead refuses by name and it
stays open with that 1 overdue, while closing it today records once
and the overdue count falls to 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import fire_safety
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def test_future_install_and_drill_close_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError, match="installed_on cannot be in the future"):
        fire_safety.add_equipment(
            store,
            ACTOR,
            code="EXT-F",
            installed_on=FUTURE,
            service_due_on=(TODAY + timedelta(days=47)).isoformat(),
            check_interval_days=30,
        )
    assert fire_safety.list_equipment(store) == []

    item = fire_safety.add_equipment(
        store,
        ACTOR,
        code="EXT-F",
        installed_on=TODAY.isoformat(),
        service_due_on=(TODAY + timedelta(days=47)).isoformat(),
        check_interval_days=30,
    )
    assert item["installed_on"] == TODAY.isoformat()
    assert len(fire_safety.list_equipment(store)) == 1

    drill = fire_safety.record_drill(
        store,
        ACTOR,
        conducted_by_staff_id=staff,
        held_on=(TODAY - timedelta(days=10)).isoformat(),
        evacuation_seconds=300,
        participants=10,
        outcome="issues_found",
        issues="blocked exit",
        follow_up_due_on=(TODAY - timedelta(days=3)).isoformat(),
    )
    assert drill["status"] == "open"
    assert len(fire_safety.fire_report(store)["drill_follow_up_overdue"]) == 1

    with pytest.raises(ValidationError, match="closed_on cannot be in the future"):
        fire_safety.close_drill(
            store,
            ACTOR,
            drill["id"],
            closed_by_staff_id=staff,
            closed_on=FUTURE,
            note="exit cleared",
        )
    assert fire_safety.list_drills(store, status="open")[0]["id"] == drill["id"]
    assert len(fire_safety.fire_report(store)["drill_follow_up_overdue"]) == 1

    closed = fire_safety.close_drill(
        store,
        ACTOR,
        drill["id"],
        closed_by_staff_id=staff,
        closed_on=TODAY.isoformat(),
        note="exit cleared",
    )
    assert closed["status"] == "closed" and closed["closed_on"] == TODAY.isoformat()
    assert len(fire_safety.fire_report(store)["drill_follow_up_overdue"]) == 0
