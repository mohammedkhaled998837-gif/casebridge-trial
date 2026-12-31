"""A settled month and individual exceptions in the following month."""

from casebridge import (
    attention,
    dse,
    fuel_tanks,
    observability,
    procurement,
    procurement_orders,
    supervision,
    utilities,
)
from tests.conftest import ACTOR, CHOICES

NOV = "2026-11-30"
DEC = "2026-12-11"


def test_local_checks_still_find_an_equipment_fault(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    staff, lead = (clinic[role]["id"] for role in ("attorney", "supervisor"))
    supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=staff,
        supervisor_staff_id=lead,
        cadence_days=90,
        starts_on=NOV,
    )
    for member, reviewer in ((staff, lead), (lead, staff)):
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=member,
            assessed_by_staff_id=reviewer,
            assessed_on=NOV,
            review_interval_days=365,
        )
    tank = fuel_tanks.add_tank(
        store, ACTOR, code="FUEL", capacity_litres=5000, bund_capacity_litres=5000, reserve_pct=20
    )
    fuel_tanks.record_inspection(
        store, ACTOR, tank["id"], inspected_by_staff_id=staff, outcome="pass", level_pct=90
    )
    before = fuel_tanks.fuel_tank_report(store)
    assert not before["bund_inadequate"] and "oil_bund_percent" in before["omitted_limits"]
    assert before["stored_litres"] == 4500
    assert not attention.attention_report(store, choices=CHOICES)["items"]
    assert not observability.health(store)["problems"]
    desk_on(DEC)
    fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=staff,
        outcome="fail",
        level_pct=14,
        leak_detected=True,
        defects_detail="Leak",
    )
    assert fuel_tanks.fuel_tank_report(store)["out_of_service"][0]["code"] == "FUEL"
    assert any(
        i["area"] == "fuel_tanks"
        for i in attention.attention_report(store, choices=CHOICES)["items"]
    )
    assert fuel_tanks.fuel_tank_report(store, as_of=NOV) == before
    assert not attention.attention_report(store, choices=CHOICES, as_of=NOV)["items"]


def test_meter_and_bill_status_are_dated(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    meter = utilities.add_meter(
        store, ACTOR, code="ELEC", tariff_cents_per_unit=25, standing_charge_cents_per_day=50
    )
    staff = clinic["attorney"]["id"]
    utilities.record_reading(
        store, ACTOR, meter["id"], recorded_by_staff_id=staff, reading_value=1200
    )
    bill = utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start="2026-11-01",
        period_end=NOV,
        billed_units=200,
        billed_cost_cents=6500,
        due_on="2026-12-10",
    )
    before = utilities.utilities_report(store)
    # 200 units at 0.25 plus 30 days at 0.50 = 65.00.
    assert before["totals"]["variance_cents"] == 0 and not before["overdue_bills"]
    desk_on(DEC)
    utilities.record_reading(
        store, ACTOR, meter["id"], recorded_by_staff_id=staff, reading_value=1300
    )
    assert utilities.utilities_report(store)["totals"]["overdue_bills"] == 1
    utilities.record_bill_outcome(store, ACTOR, bill["id"], outcome="disputed", note="Recheck")
    desk_on("2026-12-12")
    utilities.record_bill_outcome(store, ACTOR, bill["id"], outcome="paid")
    assert not utilities.utilities_report(store)["overdue_bills"]
    assert utilities.utilities_report(store, as_of=DEC)["totals"]["disputed_bills"] == 1
    assert utilities.utilities_report(store, as_of=NOV) == before


def test_repeated_invoice_dispute_preserves_the_first_one(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    supplier = procurement.add_supplier(store, ACTOR, name="Supplier", category="interpreters")
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Interpreting",
        amount_cents=20000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="interpreters",
    )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"]
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV",
        amount_cents=20000,
        received_on=NOV,
        due_on="2026-12-10",
    )
    before = procurement_orders.procurement_report(store)
    assert not before["overdue_invoices"]
    desk_on(DEC)
    assert procurement_orders.procurement_report(store)["totals"]["overdue_invoices"] == 1
    for day, status in ((DEC, "disputed"), ("2026-12-12", "received"), ("2026-12-13", "disputed")):
        desk_on(day)
        procurement_orders.transition_invoice(
            store,
            ACTOR,
            invoice["id"],
            to_status=status,
            dispute_note="Recheck" if status == "disputed" else "",
        )
    assert procurement_orders.procurement_report(store, as_of=NOV) == before
    assert (
        procurement_orders.procurement_report(store, as_of=DEC)["totals"]["disputed_invoices"] == 1
    )
    assert (
        procurement_orders.procurement_report(store, as_of="2026-12-12")["totals"]["unpaid_cents"]
        == 20000
    )
