"""PAT appliance register, tests and overdue report."""

import pytest

from casebridge import pat_testing
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_test_cycle_and_derived_due(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = pat_testing.add_appliance(
        store,
        ACTOR,
        code="ket-1",
        kind="kettle",
        test_interval_days=180,
        location_detail="secret kitchen",
    )
    assert item["overdue"] is True and item["next_due_on"] is None
    with pytest.raises(RuleError):
        pat_testing.add_appliance(store, ACTOR, code="KET-1")
    with pytest.raises(ValidationError):  # fail must name fault
        pat_testing.record_test(
            store,
            ACTOR,
            item["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-05",
        )
    failed = pat_testing.record_test(
        store,
        ACTOR,
        item["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        fault_detail="frayed cable",
    )
    assert failed["appliance_status"] == "out_of_service"
    assert "fault_detail" not in pat_testing.list_tests(store, appliance_id=item["id"])[0]
    passed = pat_testing.record_test(
        store,
        ACTOR,
        item["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-10",
        fault_detail="cable replaced",
        remedied=True,
    )
    assert passed["appliance_status"] == "in_service"
    detail = pat_testing.list_appliances(store, as_of="2026-01-11")[0]
    assert detail["next_due_on"] == "2026-07-09" and detail["ready"] is True
    with pytest.raises(ValidationError):  # no backdating tests
        pat_testing.record_test(
            store,
            ACTOR,
            item["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-01",
        )
    retired = pat_testing.retire_appliance(store, ACTOR, item["id"], note="replaced")
    assert retired["status"] == "retired" and retired["overdue"] is False
    with pytest.raises(StateError):
        pat_testing.record_test(store, ACTOR, item["id"], tested_by_staff_id=staff, outcome="pass")


def test_report_overdue_due_soon_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    old = pat_testing.add_appliance(
        store,
        ACTOR,
        code="HTR-1",
        kind="heater",
        test_interval_days=30,
        last_tested_on="2025-12-01",
        location_detail="hidden room",
    )
    soon = pat_testing.add_appliance(
        store,
        ACTOR,
        code="PC-1",
        kind="computer",
        test_interval_days=30,
        last_tested_on="2025-12-20",
    )
    pat_testing.record_test(
        store,
        ACTOR,
        soon["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-02",
        fault_detail="psu fault",
    )
    report = pat_testing.pat_report(store, as_of="2026-01-05", due_within_days=30)
    assert report["totals"]["overdue"] == 1
    assert report["totals"]["out_of_service"] == 1
    assert [e["code"] for e in report["overdue"]] == ["HTR-1"]
    assert "hidden room" not in str(report) and "psu fault" not in str(report)
    assert old["code"] == "HTR-1"
    with pytest.raises(ValidationError):
        pat_testing.list_appliances(store, status="bogus")
