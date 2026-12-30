"""Attention items for rounds 18-21, in round order."""

from datetime import date, datetime, time, timezone

from . import (
    access_adjustments,
    archive_boxes,
    cleaning,
    client_transport,
    confidential_waste,
    fire_safety,
    first_aid,
    helpdesk,
    helpers,
    interpreter_bookings,
    lone_working,
    post_room,
    ppe,
    translation_jobs,
    utilities,
    vehicle_pool,
    visitor_log,
)
from .attention_common import ItemAdder
from .makers import attention_maker
from .store import Store


# Round 18: Round-18 attention items: transport, lone working, agency, waste.
def _moment(day: date) -> datetime:
    """Pin datetime subsystems to the report date.

    For today, use the current moment so a session expected back
    later today is not flagged early; for a pinned past or future
    date, use the end of that day so the report is reproducible.
    """
    if day == date.today():
        return datetime.now(timezone.utc)
    return datetime.combine(day, time.max, tzinfo=timezone.utc)


# Round 18: Round-18 attention items: transport, lone working, agency, waste.
def _interpreters_transport_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    moment = _moment(day)

    lone = lone_working.lone_work_report(store, as_of=moment)
    for entry in lone["overdue_unescalated"]:
        add.high(
            "lone_working",
            f"{entry['staff_name']} is {entry['minutes_overdue']} minutes overdue"
            f" from a {entry['kind']} lone-working session and not yet escalated",
            helpers.row_int(entry, "session_id"),
        )
    for entry in lone["overdue"]:
        if entry["escalated"]:
            add.medium(
                "lone_working",
                f"{entry['staff_name']} is still overdue from a {entry['kind']}"
                " lone-working session (escalated)",
                helpers.row_int(entry, "session_id"),
            )

    agency = interpreter_bookings.agency_report(store, as_of=moment)
    for entry in agency["unconfirmed_soon"]:
        add.high(
            "agency_interpreters",
            f"agency interpreter booking ({entry['language']}, {entry['mode']})"
            f" starts {entry['starts_at']} and is still unconfirmed",
            helpers.row_int(entry, "booking_id"),
        )
    for entry in agency["past_unresolved"]:
        add.medium(
            "agency_interpreters",
            f"agency interpreter booking ({entry['language']}) ended"
            f" {entry['ends_at']} without an outcome",
            helpers.row_int(entry, "booking_id"),
        )

    transport = client_transport.transport_report(store, as_of=day)
    if transport["totals"]["past_expiry"]:
        add.medium(
            "transport",
            f"{transport['totals']['past_expiry']} transport voucher(s) are past"
            " expiry and not yet swept",
        )
    for entry in transport["low_stock_batches"]:
        add.low(
            "transport",
            f"transport batch {entry['code']} ({entry['mode']}) has"
            f" {entry['remaining']} voucher(s) remaining",
            helpers.row_int(entry, "batch_id"),
        )

    # No clinic full percent is on file for the attention scan, so
    # only a bin at 100% -- full by definition -- surfaces here,
    # never one judged against an invented percent.
    waste = confidential_waste.waste_report(store, as_of=day, full_percent=100)
    for entry in waste["bins_needing_collection"]:
        add.medium(
            "confidential_waste",
            f"confidential-waste bin {entry['code']} is {entry['fill_percent']}% full"
            " with no collection scheduled",
            helpers.row_int(entry, "bin_id"),
        )
    for entry in waste["overdue_collections"]:
        add.medium(
            "confidential_waste",
            f"confidential-waste collection for bin {entry['bin_code']} was due"
            f" {entry['scheduled_on']}",
            helpers.row_int(entry, "collection_id"),
        )


interpreters_transport_attention = attention_maker(_interpreters_transport_attention_body)


# Round 19: Round-19 attention items: translation, archive, vehicles, adjustments.
def _translation_archive_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    translation = translation_jobs.translation_report(store, as_of=day)
    for entry in translation["overdue"]:
        add.medium(
            "translation",
            f"translation job {entry['code']} ({entry['source_language']}->"
            f"{entry['target_language']}) was due {entry['due_on']}",
            helpers.row_int(entry, "job_id"),
        )
    for entry in translation["awaiting_check"]:
        add.low(
            "translation",
            f"translation job {entry['code']} is delivered and awaiting its check",
            helpers.row_int(entry, "job_id"),
        )

    archive = archive_boxes.archive_report(store, as_of=day)
    for entry in archive["overdue_returns"]:
        add.medium(
            "archive",
            f"archive box {entry['box_code']} was due back {entry['due_back_on']}",
            helpers.row_int(entry, "retrieval_id"),
        )
    if archive["totals"]["destruction_eligible"]:
        add.low(
            "archive",
            f"{archive['totals']['destruction_eligible']} archive box(es) are past"
            " retention review and eligible for destruction",
        )

    vehicles = vehicle_pool.vehicle_report(store, as_of=day)
    for entry in vehicles["open_critical_defects"]:
        add.high(
            "vehicles",
            f"vehicle {entry['vehicle_code']} has an open critical defect"
            f" reported {entry['reported_on']}",
            helpers.row_int(entry, "defect_id"),
        )
    for entry in vehicles["unbookable"]:
        if entry["open_critical_defects"]:
            continue
        add.medium(
            "vehicles",
            f"vehicle {entry['code']} is not bookable ({entry['status']})",
            helpers.row_int(entry, "vehicle_id"),
        )

    adjustments = access_adjustments.adjustments_report(store, as_of=day)
    for entry in adjustments["review_overdue"]:
        add.medium(
            "adjustments",
            f"{entry['kind']} adjustment review was due {entry['review_on']}",
            helpers.row_int(entry, "adjustment_id"),
        )
    if adjustments["totals"]["requested"]:
        add.low(
            "adjustments",
            f"{adjustments['totals']['requested']} adjustment request(s) await a decision",
        )


translation_archive_attention = attention_maker(_translation_archive_attention_body)


# Round 20: Round-20 attention items: visitors, post room, first aid, utilities.
def _visitors_utilities_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    end_of_day = datetime.combine(day, time(23, 59, 59), tzinfo=timezone.utc)
    visitors = visitor_log.visitor_report(store, as_of=end_of_day)
    for entry in visitors["overstayed"]:
        add.medium(
            "visitors",
            f"visitor badge {entry['badge_code']} was expected out"
            f" {entry['expected_out_at']} and is still on site",
            helpers.row_int(entry, "visit_id"),
        )

    post = post_room.post_report(store, as_of=day)
    for entry in post["delivery_overdue"]:
        add.medium(
            "post",
            f"mail dispatch {entry['code']} ({entry['service']}) was expected"
            f" delivered {entry['expected_delivery_on']}",
            helpers.row_int(entry, "dispatch_id"),
        )
    if post["totals"]["lost"]:
        add.low("post", f"{post['totals']['lost']} mail dispatch(es) recorded lost")

    aid = first_aid.first_aid_report(store, as_of=day)
    for entry in aid["out_of_service"]:
        add.high(
            "first_aid",
            f"first-aid {entry['kind']} {entry['code']} is out of service",
            helpers.row_int(entry, "equipment_id"),
        )
    for entry in aid["check_overdue"]:
        if entry["status"] == "out_of_service":
            continue
        add.medium(
            "first_aid",
            f"first-aid {entry['kind']} {entry['code']} check is overdue",
            helpers.row_int(entry, "equipment_id"),
        )
    for entry in aid["restock_required"]:
        add.medium(
            "first_aid",
            f"first-aid {entry['kind']} {entry['code']} was used and needs restock",
            helpers.row_int(entry, "equipment_id"),
        )

    utils = utilities.utilities_report(store, as_of=day)
    for entry in utils["overdue_bills"]:
        add.medium(
            "utilities",
            f"utility bill for meter {entry['meter_id']} was due {entry['due_on']}",
            helpers.row_int(entry, "bill_id"),
        )
    if utils["totals"]["disputed_bills"]:
        add.low("utilities", f"{utils['totals']['disputed_bills']} utility bill(s) under dispute")


visitors_utilities_attention = attention_maker(_visitors_utilities_attention_body)


# Round 21: Round-21 attention items: fire, cleaning, helpdesk, PPE.
def _fire_cleaning_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    fire = fire_safety.fire_report(store, as_of=day)
    for entry in fire["out_of_service"]:
        add.high(
            "fire",
            f"fire {entry['kind']} {entry['code']} is out of service",
            helpers.row_int(entry, "equipment_id"),
        )
    for entry in fire["check_overdue"]:
        if entry["status"] == "out_of_service":
            continue
        add.medium(
            "fire",
            f"fire {entry['kind']} {entry['code']} check is overdue",
            helpers.row_int(entry, "equipment_id"),
        )
    for entry in fire["service_overdue"]:
        add.medium(
            "fire",
            f"fire {entry['kind']} {entry['code']} service was due {entry['service_due_on']}",
            helpers.row_int(entry, "equipment_id"),
        )
    for entry in fire["drill_follow_up_overdue"]:
        add.medium(
            "fire",
            f"fire drill follow-up was due {entry['follow_up_due_on']}",
            helpers.row_int(entry, "id"),
        )
    for entry in fire["premises_drill_overdue"]:
        add.low(
            "fire",
            f"premises {entry['name']} has no recent fire drill",
            helpers.row_int(entry, "premises_id"),
        )

    clean = cleaning.cleaning_report(store, as_of=day)
    for entry in clean["overdue_visits"]:
        add.medium(
            "cleaning",
            f"cleaning visit scheduled {entry['scheduled_on']} has no outcome",
            helpers.row_int(entry, "id"),
        )
    for entry in clean["open_issues"]:
        if entry["severity"] == "high":
            add.medium(
                "cleaning",
                f"high-severity cleaning issue ({entry['category']}) is open",
                helpers.row_int(entry, "id"),
            )

    desk = helpdesk.helpdesk_report(store, as_of=day)
    for entry in desk["overdue"]:
        add(
            "high" if entry["priority"] in ("high", "critical") else "medium",
            "helpdesk",
            f"helpdesk ticket {entry['code']} ({entry['priority']}) was due {entry['due_on']}",
            helpers.row_int(entry, "ticket_id"),
        )
    for entry in desk["unassigned"]:
        if not entry["overdue"]:
            add.low(
                "helpdesk",
                f"helpdesk ticket {entry['code']} is unassigned",
                helpers.row_int(entry, "ticket_id"),
            )

    stock = ppe.ppe_report(store, as_of=day)
    for entry in stock["expired"]:
        add.high(
            "ppe",
            f"PPE {entry['code']} expired {entry['expiry_on']}",
            helpers.row_int(entry, "item_id"),
        )
    for entry in stock["below_reorder"]:
        if not entry["expired"]:
            add.low(
                "ppe",
                f"PPE {entry['code']} available {entry['available']}"
                f" at/below reorder {entry['reorder_level']}",
                helpers.row_int(entry, "item_id"),
            )


fire_cleaning_attention = attention_maker(_fire_cleaning_attention_body)
