"""Emergency lights: derived duration outcomes and clinic-stated interval due dates."""

import pytest

from casebridge import emergency_lighting
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_duration_outcome_derived_from_rated_minutes(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    light = emergency_lighting.add_light(
        store,
        ACTOR,
        code="el-1",
        kind="exit_sign",
        rated_duration_minutes=180,
        location_detail="secret corridor",
    )
    assert light["test_overdue"] is True
    with pytest.raises(RuleError):
        emergency_lighting.add_light(store, ACTOR, code="EL-1")
    short = emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=staff,
        test_kind="duration",
        duration_minutes=120,
        tested_on="2026-01-05",
        fault_detail="battery faded",
    )
    assert short["outcome"] == "fail" and short["light_status"] == "out_of_service"
    with pytest.raises(ValidationError):  # pass with unremedied fault
        emergency_lighting.record_test(
            store,
            ACTOR,
            light["id"],
            tested_by_staff_id=staff,
            test_kind="duration",
            duration_minutes=190,
            tested_on="2026-01-06",
            fault_detail="battery faded",
        )
    passed = emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=staff,
        test_kind="duration",
        duration_minutes=190,
        tested_on="2026-01-06",
        fault_detail="battery replaced",
        remedied=True,
    )
    assert passed["outcome"] == "pass" and passed["light_status"] == "in_service"
    detail = emergency_lighting.list_lights(store, test_interval_days=30, as_of="2026-01-20")[0]
    assert detail["next_test_due_on"] == "2026-02-05" and detail["tests"] == 2
    report = emergency_lighting.emergency_lighting_report(
        store, test_interval_days=30, as_of="2026-02-10"
    )
    assert report["totals"]["test_overdue"] == 1
    assert "secret corridor" not in str(report)


def test_functional_fail_needs_fault_and_retire(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    light = emergency_lighting.add_light(store, ACTOR, code="EL-2", last_tested_on="2026-01-01")
    with pytest.raises(ValidationError):  # no fault named
        emergency_lighting.record_test(
            store,
            ACTOR,
            light["id"],
            tested_by_staff_id=staff,
            duration_minutes=0,
            tested_on="2026-01-15",
        )
    failed = emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=staff,
        duration_minutes=0,
        tested_on="2026-01-15",
        fault_detail="lamp did not light",
    )
    assert failed["outcome"] == "fail"
    with pytest.raises(ValidationError):  # before last test
        emergency_lighting.record_test(
            store,
            ACTOR,
            light["id"],
            tested_by_staff_id=staff,
            duration_minutes=1,
            tested_on="2026-01-10",
        )
    tests = emergency_lighting.list_tests(store, light_id=light["id"])
    assert [t["outcome"] for t in tests] == ["fail"]
    retired = emergency_lighting.retire_light(store, ACTOR, light["id"], note="replaced")
    assert retired["status"] == "retired" and retired["test_overdue"] is False
    with pytest.raises(StateError):
        emergency_lighting.record_test(
            store, ACTOR, light["id"], tested_by_staff_id=staff, duration_minutes=1
        )
    with pytest.raises(ValidationError):
        emergency_lighting.list_lights(store, test_interval_days=30, kind="candle")
