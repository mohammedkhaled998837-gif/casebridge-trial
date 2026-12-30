"""A future-dated emergency light test cannot return a light to service today."""

from datetime import date, timedelta

import pytest

from casebridge import emergency_lighting
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_emergency_light_test_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    light = emergency_lighting.add_light(
        store, ACTOR, code="EL-9", rated_duration_minutes=180, last_tested_on="2026-09-01"
    )
    assert emergency_lighting.list_lights(store, test_interval_days=30)[0]["test_overdue"] is True
    with pytest.raises(ValidationError, match="tested_on cannot be in the future"):
        emergency_lighting.record_test(
            store,
            ACTOR,
            light["id"],
            tested_by_staff_id=staff,
            test_kind="duration",
            duration_minutes=190,
            tested_on=future,
        )
    with pytest.raises(ValidationError, match="last_tested_on cannot be in the future"):
        emergency_lighting.add_light(store, ACTOR, code="EL-10", last_tested_on=future)
    lights = emergency_lighting.list_lights(store, test_interval_days=30)
    assert [(row["code"], row["tests"], row["test_overdue"]) for row in lights] == [
        ("EL-9", 0, True)
    ]
    passed = emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=staff,
        test_kind="duration",
        duration_minutes=190,
        tested_on=today.isoformat(),
    )
    assert passed["outcome"] == "pass" and passed["light_status"] == "in_service"
    detail = emergency_lighting.list_lights(store, test_interval_days=30)[0]
    assert detail["next_test_due_on"] == (today + timedelta(days=30)).isoformat()
    assert detail["test_overdue"] is False and detail["tests"] == 1
