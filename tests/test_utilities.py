"""Utilities: monotonic readings, rollover, bill variance and overlap."""

import pytest

from casebridge import utilities
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR


def _meter(clinic, **overrides):
    kwargs = {"code": "ELEC-1", "tariff_cents_per_unit": 25, "standing_charge_cents_per_day": 50}
    kwargs.update(overrides)
    return utilities.add_meter(clinic["store"], ACTOR, **kwargs)


def test_readings_never_run_backwards(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    meter = _meter(clinic)
    utilities.record_reading(
        store,
        ACTOR,
        meter["id"],
        recorded_by_staff_id=staff,
        reading_value=1000,
        read_on="2026-11-01",
    )
    second = utilities.record_reading(
        store,
        ACTOR,
        meter["id"],
        recorded_by_staff_id=staff,
        reading_value=1200,
        read_on="2026-12-01",
    )
    assert second["usage_since_previous"] == 200
    with pytest.raises(ValidationError):
        utilities.record_reading(
            store,
            ACTOR,
            meter["id"],
            recorded_by_staff_id=staff,
            reading_value=1100,
            read_on="2026-12-15",
        )
    with pytest.raises(RuleError):
        utilities.record_reading(
            store,
            ACTOR,
            meter["id"],
            recorded_by_staff_id=staff,
            reading_value=1250,
            read_on="2026-12-01",
        )
    detail = utilities.list_meters(store)[0]
    assert detail["usage_between_actuals"] == 200


def test_dial_rollover_usage(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    meter = _meter(clinic, code="GAS-1", utility="gas", unit="m3", dial_digits=4)
    utilities.record_reading(
        store,
        ACTOR,
        meter["id"],
        recorded_by_staff_id=staff,
        reading_value=9900,
        read_on="2026-11-01",
    )
    rolled = utilities.record_reading(
        store,
        ACTOR,
        meter["id"],
        recorded_by_staff_id=staff,
        reading_value=150,
        read_on="2026-12-01",
    )
    assert rolled["usage_since_previous"] == 250
    with pytest.raises(ValidationError):
        utilities.record_reading(
            store,
            ACTOR,
            meter["id"],
            recorded_by_staff_id=staff,
            reading_value=10000,
            read_on="2026-12-15",
        )


def test_bill_variance_derived_from_tariff(clinic):
    store = clinic["store"]
    meter = _meter(clinic)
    bill = utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start="2026-11-01",
        period_end="2026-11-30",
        billed_units=200,
        billed_cost_cents=7000,
        due_on="2026-12-15",
    )
    assert bill["period_days"] == 30
    assert bill["expected_cost_cents"] == 200 * 25 + 30 * 50
    assert bill["variance_cents"] == 500
    with pytest.raises(RuleError):
        utilities.add_bill(
            store,
            ACTOR,
            meter["id"],
            period_start="2026-11-15",
            period_end="2026-12-14",
            billed_units=10,
            billed_cost_cents=100,
        )
    report = utilities.utilities_report(store, as_of="2026-12-20")
    assert report["totals"]["overdue_bills"] == 1
    paid = utilities.record_bill_outcome(store, ACTOR, bill["id"], outcome="paid", on="2026-12-20")
    assert paid["status"] == "paid"
    assert paid["overdue"] is False


def test_dispute_needs_note_and_serial_never_reports(clinic):
    store = clinic["store"]
    meter = _meter(clinic, meter_serial="SERIAL-SECRET")
    bill = utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start="2026-11-01",
        period_end="2026-11-30",
        billed_units=200,
        billed_cost_cents=7000,
        estimated=True,
    )
    with pytest.raises(ValidationError):
        utilities.record_bill_outcome(store, ACTOR, bill["id"], outcome="disputed")
    disputed = utilities.record_bill_outcome(
        store, ACTOR, bill["id"], outcome="disputed", note="estimated too high"
    )
    assert disputed["status"] == "disputed"
    report = utilities.utilities_report(store)
    assert "SERIAL-SECRET" not in str(report)
    assert report["totals"]["disputed_bills"] == 1
    assert len(report["estimated_bills"]) == 1
