"""Correspondence log: handling of inbound and outbound items.

Operations only. The log records that an item arrived or was sent,
who owns the response and when it is due; it does not record the
substance of any advice. Subjects and counterparties are identifying,
so the CSV register export carries metadata only.
"""

import statistics
from datetime import date

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

DIRECTIONS = ("inbound", "outbound")
CHANNELS = ("post", "email", "phone_message", "hand_delivered", "other")
STATUSES = tuple("logged assigned awaiting_response responded filed closed_no_response".split())
CONFIDENTIALITY = ("standard", "restricted")
OPEN_STATUSES = ("logged", "assigned", "awaiting_response")

# Legal moves per direction. Inbound items are answered (or closed as
# needing no response) before filing; outbound items either await a
# reply or are filed once sent.
_TRANSITIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "inbound": {
        "logged": ("assigned", "responded", "closed_no_response"),
        "assigned": ("responded", "closed_no_response"),
        "awaiting_response": ("responded", "closed_no_response"),
        "responded": ("filed",),
        "filed": (),
        "closed_no_response": ("filed",),
    },
    "outbound": {
        "logged": ("awaiting_response", "filed"),
        "assigned": ("awaiting_response", "filed"),
        "awaiting_response": ("responded", "closed_no_response"),
        "responded": ("filed",),
        "filed": (),
        "closed_no_response": ("filed",),
    },
}


def item_detail(conn: entries.Conn, item_id: int, *, as_of: date | None = None) -> entries.Record:
    item = helpers.row_dict(helpers.get_row(conn, "correspondence_items", item_id))
    day = as_of or date.today()
    due = item["response_due_on"]
    item["response_overdue"] = bool(
        item["status"] in OPEN_STATUSES and due and date.fromisoformat(str(due)) < day
    )
    item["age_days"] = entries.days_since(item, "item_on", day)
    if item["responded_on"]:
        item["response_days"] = (
            date.fromisoformat(str(item["responded_on"])) - date.fromisoformat(str(item["item_on"]))
        ).days
    else:
        item["response_days"] = None
    return item


def add_item(
    store: Store,
    actor: str,
    *,
    direction: str,
    counterparty: str,
    subject: str,
    item_on: object = None,
    channel: str = "post",
    reference: str = "",
    matter_id: int | None = None,
    person_id: int | None = None,
    assigned_staff_id: int | None = None,
    response_due_on: object = None,
    confidentiality: str = "standard",
) -> entries.Record:
    actor, direction = helpers.actor_choice(actor, direction, "direction", DIRECTIONS)
    channel = validation.require_choice(channel, "channel", CHANNELS)
    confidentiality = validation.require_choice(confidentiality, "confidentiality", CONFIDENTIALITY)
    counterparty = validation.require_text(counterparty, "counterparty")
    subject = validation.require_text(subject, "subject")
    reference = validation.optional_text(reference, "reference", max_len=120)
    day = validation.parse_date(item_on, "item_on") if item_on is not None else date.today()
    due = (
        validation.parse_date(response_due_on, "response_due_on")
        if response_due_on is not None
        else None
    )
    if due is not None and due < day:
        raise ValidationError("response_due_on must not be before item_on")
    if confidentiality == "restricted" and matter_id is None:
        raise ValidationError("restricted correspondence must be linked to a matter")
    with store.write() as conn:
        helpers.check_ref(conn, "matters", matter_id)
        helpers.check_ref(conn, "persons", person_id)
        if assigned_staff_id is not None:
            staff = helpers.get_row(conn, "staff", assigned_staff_id)
            if not staff["active"]:
                raise RuleError(f"staff {assigned_staff_id} is inactive")
        if reference:
            duplicate = conn.execute(
                "SELECT id FROM correspondence_items WHERE reference = ?", (reference,)
            ).fetchone()
            if duplicate is not None:
                raise RuleError(f"reference {reference!r} already logged as item {duplicate[0]}")
        status = (
            "assigned" if assigned_staff_id is not None and direction == "inbound" else "logged"
        )
        item_id = helpers.insert_audited(
            conn,
            actor,
            "correspondence_items",
            "correspondence.add",
            direction=direction,
            channel=channel,
            counterparty=counterparty,
            subject=subject,
            reference=reference,
            matter_id=matter_id,
            person_id=person_id,
            item_on=day.isoformat(),
            assigned_staff_id=assigned_staff_id,
            response_due_on=entries.iso_or_none(due),
            status=status,
            confidentiality=confidentiality,
            audit_detail=f"{direction} {channel}",
        )
        return item_detail(conn, item_id, as_of=day)


def assign_item(
    store: Store, actor: str, item_id: int, *, assigned_staff_id: int
) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        item = helpers.get_row(conn, "correspondence_items", item_id)
        if item["status"] not in OPEN_STATUSES:
            raise StateError(f"correspondence item {item_id} is {item['status']}")
        staff = helpers.get_row(conn, "staff", assigned_staff_id)
        if not staff["active"]:
            raise RuleError(f"staff {assigned_staff_id} is inactive")
        status = "assigned" if item["status"] == "logged" else item["status"]
        helpers.update_audited(
            conn,
            actor,
            "correspondence_items",
            item_id,
            "correspondence.assign",
            assigned_staff_id=assigned_staff_id,
            status=status,
            audit_detail=f"staff={assigned_staff_id}",
        )
        return item_detail(conn, item_id)


def transition_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    to_status: str,
    on: object = None,
    response_note: str = "",
    response_due_on: object = None,
) -> entries.Record:
    actor, to_status, day, response_note = helpers.transition_inputs(
        actor, to_status, STATUSES, on, response_note, "status/on/response_note"
    )
    due = (
        validation.parse_date(response_due_on, "response_due_on")
        if response_due_on is not None
        else None
    )
    with store.write() as conn:
        item = helpers.get_row(conn, "correspondence_items", item_id)
        allowed = _TRANSITIONS[str(item["direction"])][str(item["status"])]
        if to_status not in allowed:
            raise StateError(
                f"{item['direction']} item {item_id} is {item['status']};"
                f" cannot move to {to_status}"
            )
        if to_status == "assigned" and not item["assigned_staff_id"]:
            raise RuleError("assign a staff member before marking assigned")
        if to_status == "awaiting_response" and due is None and not item["response_due_on"]:
            raise ValidationError("response_due_on is required when awaiting a response")
        if to_status in ("responded", "closed_no_response") and not response_note:
            raise ValidationError(
                "response_note is required: record how it was answered or why none was needed"
            )
        if day < date.fromisoformat(str(item["item_on"])):
            raise ValidationError("on must not be before the item date")
        responded_on = day.isoformat() if to_status == "responded" else item["responded_on"]
        helpers.update_fields(
            conn,
            "correspondence_items",
            item_id,
            status=to_status,
            responded_on=responded_on,
            response_note=helpers.keep_empty(response_note),
            response_due_on=helpers.keep_none(entries.iso_or_none(due)),
        )
        helpers.audit(
            conn, actor, "correspondence.transition", "correspondence_items", item_id, to_status
        )
        return item_detail(conn, item_id, as_of=day)


list_items = listing.detail_lister(
    "correspondence_items|COALESCE(response_due_on, item_on), id|"
    "direction:str? status:str? matter_id:int? assigned_staff_id:int? as_of:object",
    item_detail,
    (
        "day;choice:direction;choice:status;parent:matter_id:matters;parent:assigned_staff_id:staff",
        DIRECTIONS,
        STATUSES,
    ),
)


def _correspondence_report_body(store: Store, day: date) -> entries.Record:
    items = list_items(store, as_of=day)
    open_items = [i for i in items if i["status"] in OPEN_STATUSES]
    overdue = [i for i in open_items if i["response_overdue"]]
    unassigned_inbound = [
        i for i in open_items if i["direction"] == "inbound" and not i["assigned_staff_id"]
    ]
    stale_unassigned = [i for i in unassigned_inbound if int(i["age_days"]) > 3]
    by_status = helpers.group_entries(items, "status")
    by_channel = helpers.group_entries(items, "channel")
    inbound_response_days = [
        int(i["response_days"])
        for i in items
        if i["direction"] == "inbound" and i["response_days"] is not None
    ]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "items": len(items),
            "open": len(open_items),
            "response_overdue": len(overdue),
            "unassigned_inbound": len(unassigned_inbound),
            "stale_unassigned_inbound": len(stale_unassigned),
            "restricted_open": sum(1 for i in open_items if i["confidentiality"] == "restricted"),
        },
        "response_overdue": overdue,
        "unassigned_inbound": unassigned_inbound,
        "by_status": by_status,
        "by_channel": by_channel,
        "median_inbound_response_days": (
            statistics.median(inbound_response_days) if inbound_response_days else None
        ),
    }


correspondence_report = listing.report_maker(_correspondence_report_body)
