"""Water outlets: derived verdicts, flushing due dates and report."""

import pytest

from casebridge import water_safety
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_check_verdict_derived_from_temperature_and_flush(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    hot = water_safety.add_outlet(
        store, ACTOR, code="wt-1", kind="hot_tap", location_detail="secret room"
    )
    assert hot["flush_overdue"] is True and hot["next_flush_due_on"] is None
    with pytest.raises(RuleError):
        water_safety.add_outlet(store, ACTOR, code="WT-1")
    with pytest.raises(ValidationError):  # failed check must name action
        water_safety.record_check(
            store,
            ACTOR,
            hot["id"],
            checked_by_staff_id=staff,
            flushed_minutes=3,
            temperature_tenths=450,
            checked_on="2026-01-05",
            minimum_flush_minutes=2,
        )
    failed = water_safety.record_check(
        store,
        ACTOR,
        hot["id"],
        checked_by_staff_id=staff,
        flushed_minutes=3,
        temperature_tenths=450,
        checked_on="2026-01-05",
        action_detail="raised cylinder thermostat",
        minimum_flush_minutes=2,
    )
    assert failed["verdict"] == "fail" and failed["outlet_status"] == "out_of_service"
    passed = water_safety.record_check(
        store,
        ACTOR,
        hot["id"],
        checked_by_staff_id=staff,
        flushed_minutes=2,
        temperature_tenths=550,
        checked_on="2026-01-06",
        minimum_flush_minutes=2,
    )
    assert passed["verdict"] == "pass" and passed["outlet_status"] == "in_service"
    detail = water_safety.list_outlets(store, as_of="2026-01-12")[0]
    assert detail["next_flush_due_on"] == "2026-01-13"
    assert detail["flush_overdue"] is False and detail["checks"] == 2
    report = water_safety.water_report(store, as_of="2026-01-20")
    assert report["totals"]["flush_overdue"] == 1
    assert "secret room" not in str(report)


def test_cold_band_short_flush_and_retire(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    cold = water_safety.add_outlet(
        store, ACTOR, code="WC-1", kind="cold_tap", last_flushed_on="2026-01-01"
    )
    warm = water_safety.record_check(
        store,
        ACTOR,
        cold["id"],
        checked_by_staff_id=staff,
        flushed_minutes=5,
        temperature_tenths=240,
        checked_on="2026-01-03",
        action_detail="insulated pipe run",
        minimum_flush_minutes=2,
    )
    assert warm["verdict"] == "fail"
    edge = water_safety.record_check(
        store,
        ACTOR,
        cold["id"],
        checked_by_staff_id=staff,
        flushed_minutes=5,
        temperature_tenths=200,
        checked_on="2026-01-03",
        action_detail="exactly 20C is not below 20C",
        minimum_flush_minutes=2,
    )
    assert edge["verdict"] == "fail"
    short = water_safety.record_check(
        store,
        ACTOR,
        cold["id"],
        checked_by_staff_id=staff,
        flushed_minutes=1,
        temperature_tenths=150,
        checked_on="2026-01-04",
        action_detail="re-flushed properly",
        minimum_flush_minutes=2,
    )
    assert short["verdict"] == "fail"  # under two minutes cannot pass
    with pytest.raises(ValidationError):  # before last flush
        water_safety.record_check(
            store,
            ACTOR,
            cold["id"],
            checked_by_staff_id=staff,
            flushed_minutes=3,
            checked_on="2026-01-02",
            minimum_flush_minutes=2,
        )
    checks = water_safety.list_checks(store, outlet_id=cold["id"])
    assert [c["verdict"] for c in checks] == ["fail", "fail", "fail"]
    retired = water_safety.retire_outlet(store, ACTOR, cold["id"], note="removed")
    assert retired["status"] == "retired" and retired["flush_overdue"] is False
    with pytest.raises(StateError):
        water_safety.record_check(
            store,
            ACTOR,
            cold["id"],
            checked_by_staff_id=staff,
            flushed_minutes=3,
            minimum_flush_minutes=2,
        )
    with pytest.raises(ValidationError):
        water_safety.list_outlets(store, kind="fountain")
