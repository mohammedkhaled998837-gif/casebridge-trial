"""fume hoists edges: fume cupboards, autoclaves, hoists, dock levellers."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    autoclaves,
    csv_exports,
    dock_levellers,
    fume_cupboards,
    hoists,
    observability,
)
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_fume_cupboard_containment_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    cupboard = fume_cupboards.add_cupboard(store, ACTOR, code="fc-1", sash_width_mm=1500)
    assert cupboard["test_overdue"] is True
    assert cupboard["next_test_due_on"] is None
    with pytest.raises(RuleError):
        fume_cupboards.add_cupboard(store, ACTOR, code="FC-1")
    with pytest.raises(ValidationError):
        fume_cupboards.add_cupboard(store, ACTOR, code="FC-2", min_face_velocity_cm_s=5)
    with pytest.raises(ValidationError):
        fume_cupboards.record_test(
            store,
            ACTOR,
            cupboard["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        fume_cupboards.record_test(
            store,
            ACTOR,
            cupboard["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            face_velocity_cm_s=35,
        )
    with pytest.raises(ValidationError):
        fume_cupboards.record_test(
            store,
            ACTOR,
            cupboard["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            containment_ok=False,
        )
    cupboard = fume_cupboards.record_test(
        store,
        ACTOR,
        cupboard["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        flow_monitor_ok=False,
        defects_detail="monitor dark",
    )
    assert cupboard["status"] == "in_use" and cupboard["monitor_faulty"] is True
    assert cupboard["velocity_low"] is False
    cupboard = fume_cupboards.record_test(
        store,
        ACTOR,
        cupboard["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-10",
        face_velocity_cm_s=30,
        sash_alarm_ok=False,
        containment_ok=False,
        defects_detail="low flow, alarm silent, smoke escapes",
    )
    assert cupboard["status"] == "out_of_service"
    assert cupboard["velocity_low"] is True and cupboard["containment_failed"] is True
    assert cupboard["alarm_failed"] is True
    report = fume_cupboards.cupboard_report(store, as_of="2026-02-11")
    assert len(report["out_of_service"]) == 1
    assert report["available_sash_width_mm"] == 0
    cupboard = fume_cupboards.record_test(
        store,
        ACTOR,
        cupboard["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-03-10",
        face_velocity_cm_s=55,
    )
    assert cupboard["status"] == "in_use"
    assert cupboard["next_test_due_on"] == "2027-03-10"
    with pytest.raises(ValidationError):
        fume_cupboards.record_test(
            store,
            ACTOR,
            cupboard["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-03-01",
        )
    assert len(fume_cupboards.list_tests(store, cupboard_id=cupboard["id"])) == 3
    assert fume_cupboards.list_cupboards(store, status="in_use")[0]["code"] == "FC-1"
    cupboard = fume_cupboards.decommission_cupboard(store, ACTOR, cupboard["id"], note="lab refit")
    assert cupboard["status"] == "decommissioned"
    with pytest.raises(StateError):
        fume_cupboards.record_test(
            store,
            ACTOR,
            cupboard["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-04-10",
        )
    with pytest.raises(StateError):
        fume_cupboards.decommission_cupboard(store, ACTOR, cupboard["id"], note="again")


def test_autoclave_sterilising_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    autoclave = autoclaves.add_autoclave(store, ACTOR, code="ac-1", chamber_litres=150)
    assert autoclave["test_overdue"] is True
    with pytest.raises(RuleError):
        autoclaves.add_autoclave(store, ACTOR, code="AC-1")
    with pytest.raises(ValidationError):
        autoclaves.record_test(
            store,
            ACTOR,
            autoclave["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            peak_temp_c=121,
        )
    with pytest.raises(ValidationError):
        autoclaves.record_test(
            store,
            ACTOR,
            autoclave["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            hold_minutes=1,
        )
    with pytest.raises(ValidationError):
        autoclaves.record_test(
            store,
            ACTOR,
            autoclave["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            biological_indicator_ok=False,
        )
    autoclave = autoclaves.record_test(
        store,
        ACTOR,
        autoclave["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        pressure_gauge_ok=False,
        defects_detail="gauge stuck",
    )
    assert autoclave["status"] == "in_use" and autoclave["pressure_faulty"] is True
    autoclave = autoclaves.record_test(
        store,
        ACTOR,
        autoclave["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-10",
        peak_temp_c=130,
        hold_minutes=2,
        door_seal_ok=False,
        biological_indicator_ok=False,
        defects_detail="seal perished, indicator grew",
    )
    assert autoclave["status"] == "out_of_service"
    assert autoclave["temp_low"] is True and autoclave["hold_short"] is True
    assert autoclave["seal_failed"] is True and autoclave["indicator_failed"] is True
    report = autoclaves.autoclave_report(store, as_of="2026-02-11")
    assert len(report["out_of_service"]) == 1
    assert report["available_chamber_litres"] == 0
    autoclave = autoclaves.record_test(
        store,
        ACTOR,
        autoclave["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-03-10",
        peak_temp_c=136,
        hold_minutes=4,
    )
    assert autoclave["status"] == "in_use"
    assert autoclave["next_test_due_on"] == "2026-06-09"
    assert len(autoclaves.list_tests(store, autoclave_id=autoclave["id"])) == 3
    autoclave = autoclaves.decommission_autoclave(store, ACTOR, autoclave["id"], note="replaced")
    assert autoclave["status"] == "decommissioned"
    with pytest.raises(StateError):
        autoclaves.record_test(
            store,
            ACTOR,
            autoclave["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-04-10",
        )


def test_hoist_load_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    hoist = hoists.add_hoist(store, ACTOR, code="h-1", safe_working_load_kg=250)
    assert hoist["test_overdue"] is True
    with pytest.raises(RuleError):
        hoists.add_hoist(store, ACTOR, code="H-1")
    with pytest.raises(ValidationError):
        hoists.record_test(
            store,
            ACTOR,
            hoist["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            load_test_pct_swl=80,
        )
    with pytest.raises(ValidationError):
        hoists.record_test(
            store,
            ACTOR,
            hoist["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            brake_ok=False,
        )
    hoist = hoists.record_test(
        store,
        ACTOR,
        hoist["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        battery_ok=False,
        defects_detail="battery flat",
    )
    assert hoist["status"] == "in_use" and hoist["battery_faulty"] is True
    hoist = hoists.record_test(
        store,
        ACTOR,
        hoist["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-10",
        load_test_pct_swl=90,
        brake_ok=False,
        emergency_lower_ok=False,
        defects_detail="brake slips, lowering jammed",
    )
    assert hoist["status"] == "out_of_service"
    assert hoist["load_short"] is True and hoist["brake_failed"] is True
    assert hoist["emergency_failed"] is True
    report = hoists.hoist_report(store, as_of="2026-02-11")
    assert len(report["out_of_service"]) == 1
    assert report["available_swl_kg"] == 0
    hoist = hoists.record_test(
        store,
        ACTOR,
        hoist["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-03-10",
        load_test_pct_swl=125,
    )
    assert hoist["status"] == "in_use"
    assert hoist["next_test_due_on"] == "2026-09-08"
    assert len(hoists.list_tests(store, hoist_id=hoist["id"])) == 3
    hoist = hoists.decommission_hoist(store, ACTOR, hoist["id"], note="frame cracked")
    assert hoist["status"] == "decommissioned"
    with pytest.raises(StateError):
        hoists.record_test(
            store,
            ACTOR,
            hoist["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-04-10",
        )


def test_dock_leveller_check_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    leveller = dock_levellers.add_leveller(store, ACTOR, code="dl-1", capacity_kg=8000)
    assert leveller["check_overdue"] is True
    with pytest.raises(RuleError):
        dock_levellers.add_leveller(store, ACTOR, code="DL-1")
    with pytest.raises(ValidationError):
        dock_levellers.record_check(
            store,
            ACTOR,
            leveller["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            drift_mm=40,
        )
    with pytest.raises(ValidationError):
        dock_levellers.record_check(
            store,
            ACTOR,
            leveller["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            lip_ok=False,
        )
    leveller = dock_levellers.record_check(
        store,
        ACTOR,
        leveller["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-10",
        safety_leg_ok=False,
        defects_detail="prop bent",
    )
    assert leveller["status"] == "in_use" and leveller["safety_leg_faulty"] is True
    leveller = dock_levellers.record_check(
        store,
        ACTOR,
        leveller["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-02-10",
        drift_mm=25,
        lip_ok=False,
        hydraulic_ok=False,
        defects_detail="drifts under load, lip hinge seized",
    )
    assert leveller["status"] == "out_of_service"
    assert leveller["drift_high"] is True and leveller["lip_failed"] is True
    assert leveller["hydraulic_failed"] is True
    report = dock_levellers.leveller_report(store, as_of="2026-02-11")
    assert len(report["out_of_service"]) == 1
    assert report["available_capacity_kg"] == 0
    leveller = dock_levellers.record_check(
        store,
        ACTOR,
        leveller["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-03-10",
        drift_mm=2,
    )
    assert leveller["status"] == "in_use"
    assert leveller["next_check_due_on"] == "2026-09-08"
    assert len(dock_levellers.list_checks(store, leveller_id=leveller["id"])) == 3
    leveller = dock_levellers.decommission_leveller(
        store, ACTOR, leveller["id"], note="pit rebuilt"
    )
    assert leveller["status"] == "decommissioned"
    with pytest.raises(StateError):
        dock_levellers.record_check(
            store,
            ACTOR,
            leveller["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-04-10",
        )


def test_fume_hoists_attention_exports_and_health(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    cupboard = fume_cupboards.add_cupboard(
        store, ACTOR, code="FC-9", location_detail="secret lab corner"
    )
    fume_cupboards.record_test(
        store,
        ACTOR,
        cupboard["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        face_velocity_cm_s=20,
        defects_detail="private defect note",
    )
    autoclaves.add_autoclave(store, ACTOR, code="AC-9")
    items = attention.attention_report(store, as_of="2026-01-11", choices=CHOICES)["items"]
    areas = {(i["area"], i["severity"]) for i in items}
    assert ("fume_cupboards", "high") in areas
    assert ("autoclaves", "medium") in areas
    for name in (
        "fume_cupboards",
        "fume_cupboard_tests",
        "autoclaves",
        "autoclave_tests",
        "hoists",
        "hoist_tests",
        "dock_levellers",
        "dock_leveller_checks",
    ):
        columns, query = csv_exports.EXPORT_QUERIES[name]
        assert "location_detail" not in columns
        assert "defects_detail" not in columns
        assert "note" not in columns
        store.conn.execute(query).fetchall()
    health = observability.health(store)
    assert health["fume_cupboards_out_of_service"] == 1
    assert health["autoclave_test_overdue"] == 1
    assert health["schema_version"] == 46
