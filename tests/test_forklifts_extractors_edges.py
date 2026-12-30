"""forklifts extractors edges: forklifts, pallet racking, access platforms, dust extractors."""

import pytest
from conftest import CHOICES

from casebridge import (
    access_platforms,
    attention,
    csv_exports,
    dust_extractors,
    forklifts,
    observability,
    pallet_racking,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_forklift_isolation_and_reported_beacon(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    truck = forklifts.add_forklift(store, ACTOR, code="FL-1", rated_capacity_kg=2000)
    assert truck["test_overdue"] is True
    with pytest.raises(RuleError):
        forklifts.add_forklift(store, ACTOR, code="FL-1")
    result = forklifts.record_test(
        store,
        ACTOR,
        truck["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        load_test_kg=2000,
        beacon_ok=False,
    )
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    result = forklifts.record_test(
        store,
        ACTOR,
        truck["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        load_test_kg=2000,
        chain_wear_pct=9,
    )
    assert result["status"] == "out_of_service" and result["chain_worn"] is True
    with pytest.raises(ValidationError):
        forklifts.record_test(
            store,
            ACTOR,
            truck["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            load_test_kg=1000,
        )
    result = forklifts.record_test(
        store,
        ACTOR,
        truck["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
        load_test_kg=2000,
    )
    assert result["status"] == "in_use"
    report = forklifts.forklift_report(store, as_of="2026-01-08")
    assert report["available_capacity_kg"] == 2000
    assert len(forklifts.list_tests(store, forklift_id=truck["id"])) == 3


def test_racking_bay_lean_and_clips(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    bay = pallet_racking.add_bay(store, ACTOR, code="RK-1", pallet_positions=30)
    result = pallet_racking.record_check(
        store,
        ACTOR,
        bay["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-05",
        load_notice_ok=False,
    )
    assert result["status"] == "in_use" and result["notice_missing"] is True
    result = pallet_racking.record_check(
        store,
        ACTOR,
        bay["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-06",
        upright_lean_mm=40,
    )
    assert result["status"] == "out_of_service" and result["lean_excessive"] is True
    report = pallet_racking.bay_report(store, as_of="2026-01-07")
    assert report["available_pallet_positions"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        pallet_racking.record_check(
            store,
            ACTOR,
            bay["id"],
            checked_by_staff_id=staff,
            outcome="fail",
            checked_on="2026-01-07",
        )


def test_access_platform_tilt_and_battery(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    platform = access_platforms.add_platform(store, ACTOR, code="AP-1")
    result = access_platforms.record_test(
        store,
        ACTOR,
        platform["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        battery_ok=False,
    )
    assert result["status"] == "in_use" and result["battery_faulty"] is True
    result = access_platforms.record_test(
        store,
        ACTOR,
        platform["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        tilt_alarm_ok=False,
        defects_detail="tilt alarm silent",
    )
    assert result["status"] == "out_of_service" and result["tilt_alarm_failed"] is True
    access_platforms.decommission_platform(store, ACTOR, platform["id"], note="retired")
    with pytest.raises(StateError):
        access_platforms.record_test(
            store,
            ACTOR,
            platform["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_dust_extractor_velocity_and_gauge(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    extractor = dust_extractors.add_extractor(store, ACTOR, code="DE-1", hood_count=6)
    result = dust_extractors.record_test(
        store,
        ACTOR,
        extractor["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = dust_extractors.record_test(
        store,
        ACTOR,
        extractor["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        capture_velocity_cm_s=20,
    )
    assert result["status"] == "out_of_service" and result["velocity_low"] is True
    report = dust_extractors.extractor_report(store, as_of="2026-01-07")
    assert report["available_hoods"] == 0


def test_forklifts_extractors_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    truck = forklifts.add_forklift(
        store, ACTOR, code="FL-9", location_detail="secret bay", last_test_on="2025-01-01"
    )
    forklifts.record_test(
        store,
        ACTOR,
        truck["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        brake_ok=False,
        defects_detail="brake pedal soft",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "forklifts" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 44
    assert health["forklifts_out_of_service"] == 1
    assert health["forklift_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["forklifts"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret bay" not in str([tuple(r) for r in rows])
