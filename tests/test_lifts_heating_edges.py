"""lifts heating edges: lifts, heating, kitchen fridges, defibrillators."""

import pytest
from conftest import CHOICES

from casebridge import attention, defibrillators, heating, kitchen_fridges, lifts, observability
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def _pin_equipment_day(monkeypatch, day):
    """Pin the equipment engine's today to the scenario day."""
    from datetime import date

    from casebridge import equipment_engine

    class _FixedDate(date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(day)

    monkeypatch.setattr(equipment_engine, "date", _FixedDate)


def _pin_health_day(monkeypatch, day):
    """Pin health's SQL today (SQLite date('now')) to the scenario day."""
    from casebridge import observability

    real_declared = observability.declared_counts
    real_equipment = observability.equipment_counts

    def declared(conn, specs):
        return real_declared(
            conn,
            tuple(
                spec.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
                for spec in specs
            ),
        )

    class _Conn:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *args):
            sql = (
                sql.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
            )
            return self._conn.execute(sql, *args)

    monkeypatch.setattr(observability, "declared_counts", declared)
    monkeypatch.setattr(
        observability, "equipment_counts", lambda specs, conn: real_equipment(specs, _Conn(conn))
    )


def test_lift_isolation_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    lift = lifts.add_lift(store, ACTOR, code="lift-1", service_interval_days=182)
    assert lift["service_overdue"] is True and lift["next_service_due_on"] is None
    with pytest.raises(ValidationError):
        lifts.record_service(
            store,
            ACTOR,
            lift["id"],
            serviced_by_staff_id=staff,
            outcome="fail",
            serviced_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        lifts.record_service(
            store,
            ACTOR,
            lift["id"],
            serviced_by_staff_id=staff,
            outcome="pass",
            serviced_on="2026-01-10",
            alarm_tested=False,
        )
    lift = lifts.record_service(
        store,
        ACTOR,
        lift["id"],
        serviced_by_staff_id=staff,
        outcome="fail",
        serviced_on="2026-01-10",
        defects_detail="door sensor",
    )
    assert lift["status"] == "isolated" and lift["next_service_due_on"] == "2026-07-11"
    lift = lifts.record_service(
        store,
        ACTOR,
        lift["id"],
        serviced_by_staff_id=staff,
        outcome="advisory",
        serviced_on="2026-01-20",
        defects_detail="worn guide shoes",
    )
    assert lift["status"] == "in_use" and lift["latest_outcome"] == "advisory"
    report = lifts.lift_report(store, as_of="2026-08-01")
    assert len(report["service_overdue"]) == 1 and len(report["advisory"]) == 1
    with pytest.raises(RuleError):
        lifts.add_lift(store, ACTOR, code="LIFT-1")
    lifts.decommission_lift(store, ACTOR, lift["id"], note="replaced")
    with pytest.raises(StateError):
        lifts.record_service(store, ACTOR, lift["id"], serviced_by_staff_id=staff, outcome="pass")


def test_heating_verdict_bands(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    assert [
        heating.verdict_for(f, p) for f, p in ((70, 15), (78, 15), (70, 11), (90, 15), (70, 30))
    ] == ["safe", "caution", "caution", "unsafe", "unsafe"]
    boiler = heating.add_boiler(store, ACTOR, code="boiler-1", last_service_on="2025-01-01")
    assert boiler["service_overdue"] is True
    with pytest.raises(ValidationError):
        heating.record_check(
            store,
            ACTOR,
            boiler["id"],
            checked_by_staff_id=staff,
            flow_temp_c=90,
            pressure_bar_x10=15,
            checked_on="2026-01-10",
        )
    boiler = heating.record_check(
        store,
        ACTOR,
        boiler["id"],
        checked_by_staff_id=staff,
        flow_temp_c=90,
        pressure_bar_x10=15,
        checked_on="2026-01-10",
        action_detail="isolated and vented",
    )
    assert boiler["status"] == "isolated" and boiler["verdict"] == "unsafe"
    boiler = heating.record_check(
        store,
        ACTOR,
        boiler["id"],
        checked_by_staff_id=staff,
        flow_temp_c=70,
        pressure_bar_x10=15,
        checked_on="2026-01-12",
    )
    assert boiler["status"] == "in_use" and boiler["pressure_bar"] == 1.5
    boiler = heating.record_service(store, ACTOR, boiler["id"], serviced_on="2026-01-15")
    assert boiler["next_service_due_on"] == "2027-01-15"
    report = heating.heating_report(store, as_of="2026-01-16")
    assert report["isolated"] == [] and report["never_checked"] == []


def test_fridge_quarantine_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    fridge = kitchen_fridges.add_fridge(store, ACTOR, code="fridge-1", target_max_c_x10=50)
    assert fridge["target_max_c"] == 5.0
    freezer = kitchen_fridges.add_fridge(
        store, ACTOR, code="freezer-1", kind="freezer", target_max_c_x10=-180
    )
    assert freezer["target_max_c"] == -18.0
    with pytest.raises(ValidationError):
        kitchen_fridges.record_log(
            store,
            ACTOR,
            fridge["id"],
            recorded_by_staff_id=staff,
            temp_c_x10=80,
            recorded_on="2026-01-10",
        )
    fridge = kitchen_fridges.record_log(
        store,
        ACTOR,
        fridge["id"],
        recorded_by_staff_id=staff,
        temp_c_x10=80,
        recorded_on="2026-01-10",
        action_detail="door seal checked",
    )
    assert fridge["warm"] is True and fridge["status"] == "in_use"
    fridge = kitchen_fridges.record_log(
        store,
        ACTOR,
        fridge["id"],
        recorded_by_staff_id=staff,
        temp_c_x10=75,
        recorded_on="2026-01-11",
        action_detail="stock moved",
        stock_discarded=True,
    )
    assert fridge["status"] == "quarantined" and fridge["warm_logs"] == 2
    fridge = kitchen_fridges.record_log(
        store,
        ACTOR,
        fridge["id"],
        recorded_by_staff_id=staff,
        temp_c_x10=40,
        recorded_on="2026-01-12",
    )
    assert fridge["status"] == "in_use" and fridge["latest_temp_c"] == 4.0
    report = kitchen_fridges.fridge_report(store, as_of="2026-01-13")
    assert report["quarantined"] == [] and len(report["never_logged"]) == 1


def test_defibrillator_readiness(clinic, monkeypatch):
    _pin_equipment_day(monkeypatch, "2026-01-10")
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = defibrillators.add_defibrillator(
        store,
        ACTOR,
        code="aed-1",
        check_interval_days=30,
        pads_expire_on="2027-06-01",
        battery_expire_on="2028-01-01",
    )
    assert unit["ready"] is False and unit["status"] == "not_ready"
    unit = defibrillators.record_check(
        store,
        ACTOR,
        unit["id"],
        checked_by_staff_id=staff,
        self_test="pass",
        checked_on="2026-01-10",
    )
    assert unit["ready"] is True and unit["status"] == "ready"
    assert unit["next_check_due_on"] == "2026-02-09"
    report = defibrillators.defibrillator_report(store, as_of="2027-07-01")
    assert len(report["not_ready"]) == 1 and len(report["check_overdue"]) == 1
    with pytest.raises(ValidationError):
        defibrillators.record_check(
            store,
            ACTOR,
            unit["id"],
            checked_by_staff_id=staff,
            self_test="fail",
            checked_on="2027-07-02",
        )
    unit = defibrillators.replace_consumables(store, ACTOR, unit["id"], pads_expire_on="2029-06-01")
    assert unit["pads_expired"] is False
    with pytest.raises(ValidationError):
        defibrillators.replace_consumables(store, ACTOR, unit["id"])


def _seed(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    lift = lifts.add_lift(store, ACTOR, code="LIFT-9")
    lifts.record_service(
        store,
        ACTOR,
        lift["id"],
        serviced_by_staff_id=staff,
        outcome="fail",
        serviced_on="2026-01-10",
        defects_detail="door sensor",
    )
    boiler = heating.add_boiler(store, ACTOR, code="BOILER-9")
    heating.record_check(
        store,
        ACTOR,
        boiler["id"],
        checked_by_staff_id=staff,
        flow_temp_c=90,
        pressure_bar_x10=15,
        checked_on="2026-01-10",
        action_detail="isolated",
    )
    fridge = kitchen_fridges.add_fridge(store, ACTOR, code="FRIDGE-9", target_max_c_x10=50)
    for day in ("2026-01-10", "2026-01-11"):
        kitchen_fridges.record_log(
            store,
            ACTOR,
            fridge["id"],
            recorded_by_staff_id=staff,
            temp_c_x10=80,
            recorded_on=day,
            action_detail="checked seal",
        )
    defibrillators.add_defibrillator(store, ACTOR, code="AED-9", check_interval_days=30)
    return store


def test_attention_surfaces_lifts_heating(clinic):
    store = _seed(clinic)
    report = attention.attention_report(store, as_of="2026-01-12", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"lifts", "heating", "kitchen_fridges", "defibrillators"} <= areas


def test_health_and_metrics_counts(clinic, monkeypatch):
    _pin_health_day(monkeypatch, "2026-01-12")
    store = _seed(clinic)
    health = observability.health(store)
    assert health["schema_version"] == 50
    assert health["lifts_isolated"] == 1
    assert health["boilers_isolated"] == 1
    assert health["fridges_quarantined"] == 1
    assert health["defibrillators_not_ready"] == 1
    metrics = observability.metrics_text(store)
    assert "casebridge_lifts_isolated 1" in metrics
    assert "casebridge_defibrillators_not_ready 1" in metrics
