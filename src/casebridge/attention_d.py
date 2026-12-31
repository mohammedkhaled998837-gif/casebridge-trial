"""Attention items for rounds 22-25, in round order."""

from datetime import date

from . import (
    access_equipment,
    air_quality,
    asbestos,
    continuity,
    coshh,
    dse,
    emergency_lighting,
    gift_aid,
    gritting,
    library,
    lost_property,
    parking,
    pat_testing,
    pest_control,
    reminders,
    water_safety,
)
from .attention_common import Item, ItemAdder, item_adder
from .makers import attention_maker
from .store import Store


# Round 22: Round-22 attention items: PAT, reminders, parking, library.
def _pat_reminders_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    pat = pat_testing.pat_report(store, as_of=day)
    for entry in pat["out_of_service"]:
        add.high(
            "pat",
            f"PAT {entry['kind']} {entry['code']} is out of service",
            int(entry["appliance_id"]),
        )
    for entry in pat["overdue"]:
        if entry["status"] == "out_of_service":
            continue
        add.medium(
            "pat",
            f"PAT {entry['kind']} {entry['code']} test is overdue",
            int(entry["appliance_id"]),
        )
    for entry in pat["due_soon"]:
        if not entry["overdue"]:
            add.low(
                "pat",
                f"PAT {entry['kind']} {entry['code']} test due {entry['next_due_on']}",
                int(entry["appliance_id"]),
            )

    rem = reminders.reminders_report(store, as_of=day)
    for entry in rem["overdue"]:
        add.medium(
            "reminders",
            f"{entry['channel']} reminder for appointment {entry['appointment_id']}"
            f" was due {entry['scheduled_on']}",
            entry["id"],
        )
    for entry in rem["due_today"]:
        add.high(
            "reminders",
            f"{entry['channel']} reminder for appointment {entry['appointment_id']} is due today",
            entry["id"],
        )
    for entry in rem["unconfirmed"]:
        add.medium(
            "reminders",
            f"{entry['channel']} reminder for appointment"
            f" {entry['appointment_id']} sent but unconfirmed",
            entry["id"],
        )
    for entry in rem["failed"]:
        add.low(
            "reminders",
            f"{entry['channel']} reminder for appointment {entry['appointment_id']}"
            " failed after attempts",
            entry["id"],
        )

    park = parking.parking_report(store, as_of=day)
    for entry in park["expiring_permits"]:
        add.low(
            "parking",
            f"parking permit for bay {entry['bay_id']} expires {entry['ends_on']}",
            entry["id"],
        )
    if park["totals"]["accessible_free"] == 0 and any(
        b["kind"] == "accessible" and b["status"] == "active" for b in park["bays"]
    ):
        add.medium("parking", "no accessible parking bay is free")

    lib = library.library_report(store, as_of=day)
    for entry in lib["overdue_loans"]:
        add.medium("library", f"library loan {entry['id']} was due {entry['due_on']}", entry["id"])


pat_reminders_attention = attention_maker(_pat_reminders_attention_body)


# Round 23: Round-23 attention items: water, emergency lighting, DSE, access.
def _water_access_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    water = water_safety.water_report(store, as_of=day)
    for entry in water["out_of_service"]:
        add.high(
            "water",
            f"water {entry['kind']} {entry['code']} is out of service",
            int(entry["outlet_id"]),
        )
    for entry in water["overdue"]:
        if entry["status"] == "out_of_service":
            continue
        add.medium(
            "water",
            f"water {entry['kind']} {entry['code']} flush is overdue",
            int(entry["outlet_id"]),
        )

    for entry in emergency_lighting.attention_lights(store):
        if entry["status"] == "out_of_service":
            add.high(
                "emergency_lighting",
                f"emergency light {entry['code']} is out of service",
                int(entry["id"]),
            )
        else:
            add.medium(
                "emergency_lighting",
                f"emergency light {entry['code']} has never been tested",
                int(entry["id"]),
            )

    dse_data = dse.dse_report(store, as_of=day)
    for entry in dse_data["overdue_actions"]:
        add.medium("dse", f"DSE action {entry['id']} was due {entry['due_on']}", entry["id"])
    for entry in dse_data["review_overdue"]:
        add.low(
            "dse",
            f"DSE review for staff {entry['staff_id']} was due {entry['review_due_on']}",
            int(entry["assessment_id"]),
        )
    if dse_data["never_assessed_staff_ids"]:
        add.low("dse", f"{len(dse_data['never_assessed_staff_ids'])} staff have no DSE assessment")

    access = access_equipment.access_report(store, as_of=day)
    for entry in access["quarantined"]:
        add.high(
            "access",
            f"access {entry['kind']} {entry['code']} is quarantined",
            int(entry["equipment_id"]),
        )
    for entry in access["overdue"]:
        if entry["status"] == "quarantined":
            continue
        add.medium(
            "access",
            f"access {entry['kind']} {entry['code']} inspection is overdue",
            int(entry["equipment_id"]),
        )


# Private: asbestos_coshh_attention below reuses it, so the registry
# must not also collect it as a builder of its own (its items would
# appear twice in the report).
_water_access_attention = attention_maker(_water_access_attention_body)


# Round 24: Round-24 attention items: asbestos, COSHH, lost property, Gift Aid.
def asbestos_coshh_attention(store: Store, day: date) -> list[Item]:
    items: list[Item] = _water_access_attention(store, day)

    add = item_adder(items)

    asbestos_data = asbestos.asbestos_report(store, as_of=day)
    for entry in asbestos_data["action_required"]:
        add.high(
            "asbestos",
            f"asbestos {entry['kind']} {entry['code']} requires action"
            f" (condition {entry['condition']})",
            int(entry["material_id"]),
        )
    for entry in asbestos_data["overdue"]:
        if entry["status"] == "action_required":
            continue
        add.medium(
            "asbestos",
            f"asbestos {entry['kind']} {entry['code']} inspection is overdue",
            int(entry["material_id"]),
        )

    coshh_data = coshh.coshh_report(store, as_of=day)
    for entry in coshh_data["quarantined"]:
        add.high("coshh", f"chemical {entry['code']} is quarantined", int(entry["chemical_id"]))
    for entry in coshh_data["expired"]:
        if entry["status"] == "quarantined":
            continue
        add.high(
            "coshh",
            f"chemical {entry['code']} expired {entry['expires_on']}",
            int(entry["chemical_id"]),
        )
    for entry in coshh_data["assessment_overdue"]:
        if entry["status"] == "quarantined" or entry["expired"]:
            continue
        add.medium(
            "coshh", f"chemical {entry['code']} assessment is overdue", int(entry["chemical_id"])
        )

    lost = lost_property.lost_property_report(store, as_of=day)
    for entry in lost["retention_passed"]:
        add.low(
            "lost_property",
            f"lost property {entry['reference']} passed retention {entry['retention_deadline_on']}",
            int(entry["item_id"]),
        )

    aid = gift_aid.gift_aid_report(store, as_of=day)
    for entry in aid["repayments_due"]:
        add.high(
            "gift_aid",
            f"gift aid claim {entry['reference']} has "
            f"{entry['repayment_due_cents']} minor units to give back, "
            "or to take off the claim before payment. Record with gift-aid-claim-return",
            int(entry["claim_id"]),
        )
    for entry in aid["awaiting_payment"]:
        if int(entry["days_since_submitted"] or 0) >= 30:
            add.medium(
                "gift_aid",
                f"gift aid claim {entry['reference']} unpaid for"
                f" {entry['days_since_submitted']} days",
                int(entry["claim_id"]),
            )
    if aid["unclaimed"]["donations"]:
        add.low("gift_aid", f"{aid['unclaimed']['donations']} declared donations are unclaimed")
    return items


# Round 25: Round-25 attention items: pest, gritting, air quality, continuity.
def _air_continuity_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    pest = pest_control.pest_report(store, as_of=day)
    for entry in pest["in_treatment"]:
        add.high(
            "pest_control",
            f"pest contract {entry['code']} has high {entry['pest']} activity",
            int(entry["contract_id"]),
        )
    for entry in pest["visit_overdue"]:
        if entry["status"] == "treatment":
            continue
        add.medium(
            "pest_control",
            f"pest contract {entry['code']} visit is overdue",
            int(entry["contract_id"]),
        )

    grit = gritting.gritting_report(store, as_of=day)
    for entry in grit["empty"]:
        add.high("gritting", f"salt store {entry['code']} is empty", int(entry["store_id"]))
    for entry in grit["below_minimum"]:
        if entry["stock_kg"] == 0:
            continue
        add.medium(
            "gritting",
            f"salt store {entry['code']} below minimum ({entry['stock_kg']}kg)",
            int(entry["store_id"]),
        )

    air = air_quality.air_report(store, as_of=day)
    for entry in air["poor_air"]:
        add.medium(
            "air_quality",
            f"air monitor {entry['code']} latest band {entry['latest_band']}"
            f" ({entry['latest_co2_ppm']}ppm)",
            int(entry["monitor_id"]),
        )
    for entry in air["calibration_overdue"]:
        add.low(
            "air_quality",
            f"air monitor {entry['code']} calibration is overdue",
            int(entry["monitor_id"]),
        )

    cont = continuity.continuity_report(store, as_of=day)
    for entry in cont["overdue_actions"]:
        add.medium(
            "continuity",
            f"continuity action {entry['action_id']} overdue since {entry['due_on']}",
            int(entry["action_id"]),
        )


air_continuity_attention = attention_maker(_air_continuity_attention_body)
