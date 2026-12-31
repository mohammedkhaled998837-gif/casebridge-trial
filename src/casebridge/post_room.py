"""Post room: outgoing mail, courier dispatches and franking credit.

Operations only. A dispatch records that a letter or parcel
(described by kind, never by content) was prepared, sent by a named
service and, where the service is tracked, delivered or returned.
Recorded and courier services must carry a tracking reference
before they can be sent. Franked postage is paid from a credit
balance: top-ups add credit, sending franked mail deducts its
postage in the same transaction, and the balance can never go
negative, so the machine cannot be run past its credit. Tracking
and proof references and return reasons never export or report.
"""

from datetime import date

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("letter", "parcel", "documents")
SERVICES = ("standard", "franked", "recorded", "courier", "hand_delivered")
TRACKED_SERVICES = ("recorded", "courier")
STATUSES = ("prepared", "sent", "delivered", "returned", "lost", "cancelled")
OPEN_STATUSES = ("prepared", "sent")


def franking_balance_cents(conn: entries.Conn, day: date | None = None) -> int:
    end = (day or validation.today()).isoformat()
    topped = helpers.sum_rows(
        conn, "amount_cents", "franking_credits WHERE topped_up_on <= ?", (end,)
    )
    spent = helpers.sum_rows(
        conn, "postage_cents", "mail_dispatches WHERE service='franked' AND sent_on <= ?", (end,)
    )
    return topped - spent


def _dispatch_flags(
    conn: entries.Conn, dispatch: entries.Record, day: date, dispatch_id: int
) -> None:
    history.restore(conn, "mail_dispatches", dispatch, day)
    if dispatch["sent_on"] and dispatch["sent_on"] > day.isoformat():
        dispatch.update(status="prepared", sent_on=None, delivered_on=None)
    elif dispatch["delivered_on"] and dispatch["delivered_on"] > day.isoformat():
        dispatch.update(status="sent", delivered_on=None)
    dispatch["delivery_overdue"] = bool(
        dispatch["status"] == "sent"
        and dispatch["expected_delivery_on"]
        and helpers.row_text(dispatch, "expected_delivery_on") < day.isoformat()
    )
    dispatch["tracked"] = dispatch["service"] in TRACKED_SERVICES


dispatch_detail = listing.detail_maker("mail_dispatches", _dispatch_flags, id_name="dispatch_id")


def top_up_franking(
    store: Store,
    actor: str,
    *,
    topped_up_by_staff_id: int,
    amount_cents: int,
    topped_up_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=100_000_000
    )
    day = validation.require_not_future(
        validation.as_of_day(topped_up_on, "topped_up_on"), "topped_up_on"
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, topped_up_by_staff_id)
        cur = conn.execute(
            "INSERT INTO franking_credits (topped_up_by_staff_id, topped_up_on,"
            " amount_cents, note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                topped_up_by_staff_id,
                day.isoformat(),
                amount_cents,
                note,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        credit_id = helpers.last_id(cur)
        helpers.audit(
            conn, actor, "post.franking_topup", "franking_credits", credit_id, str(amount_cents)
        )
        credit = helpers.fetch_dict(conn, "franking_credits", credit_id)
        credit["balance_cents"] = franking_balance_cents(conn)
        return credit


def prepare_dispatch(
    store: Store,
    actor: str,
    *,
    code: str,
    prepared_by_staff_id: int,
    kind: str = "letter",
    service: str = "standard",
    postage_cents: int = 0,
    expected_delivery_on: object = None,
    matter_id: int | None = None,
    person_id: int | None = None,
    supplier_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    kind, service = helpers.choice_pair(kind, "kind", KINDS, service, "service", SERVICES)
    postage_cents = validation.require_int(
        postage_cents, "postage_cents", minimum=0, maximum=10_000_000
    )
    expected = (
        validation.parse_date(expected_delivery_on, "expected_delivery_on")
        if expected_delivery_on is not None
        else None
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, prepared_by_staff_id)
        helpers.check_ref(conn, "matters", matter_id)
        helpers.check_ref(conn, "persons", person_id)
        helpers.check_ref(conn, "suppliers", supplier_id)
        if conn.execute("SELECT id FROM mail_dispatches WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"mail dispatch {code} already exists")
        cur = conn.execute(
            "INSERT INTO mail_dispatches (code, kind, service, matter_id, person_id,"
            " supplier_id, prepared_by_staff_id, postage_cents, expected_delivery_on,"
            " note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                code,
                kind,
                service,
                matter_id,
                person_id,
                supplier_id,
                prepared_by_staff_id,
                postage_cents,
                entries.iso_or_none(expected),
                note,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        dispatch_id = helpers.last_id(cur)
        helpers.audit(conn, actor, "post.dispatch_prepare", "mail_dispatches", dispatch_id, code)
        return dispatch_detail(conn, dispatch_id)


def send_dispatch(
    store: Store,
    actor: str,
    dispatch_id: int,
    *,
    sent_by_staff_id: int,
    on: object = None,
    tracking_ref: str = "",
    proof_ref: str = "",
    postage_cents: int | None = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    tracking_ref = validation.optional_text(tracking_ref, "tracking_ref", max_len=200)
    proof_ref = validation.optional_text(proof_ref, "proof_ref", max_len=200)
    if postage_cents is not None:
        postage_cents = validation.require_int(
            postage_cents, "postage_cents", minimum=0, maximum=10_000_000
        )
    with store.write() as conn:
        dispatch = helpers.get_row(conn, "mail_dispatches", dispatch_id)
        if dispatch["status"] != "prepared":
            raise StateError(f"mail dispatch {dispatch_id} is {dispatch['status']}")
        helpers.active_staff(conn, sent_by_staff_id)
        tracking = tracking_ref or helpers.row_text(dispatch, "tracking_ref")
        if dispatch["service"] in TRACKED_SERVICES and not tracking:
            raise ValidationError(f"{dispatch['service']} dispatch needs a tracking reference")
        postage = (
            postage_cents
            if postage_cents is not None
            else helpers.row_int(dispatch, "postage_cents")
        )
        if dispatch["service"] == "franked" and postage > min(
            franking_balance_cents(conn), franking_balance_cents(conn, day)
        ):
            raise RuleError("franking balance is too low for this postage. Use franking-top-up")
        if dispatch["expected_delivery_on"] and helpers.row_text(
            dispatch, "expected_delivery_on"
        ) < (day.isoformat()):
            raise ValidationError("expected_delivery_on is before the sent date")
        history.remember(conn, "mail_dispatches", dispatch, day)
        conn.execute(
            "UPDATE mail_dispatches SET status = 'sent', sent_by_staff_id = ?,"
            " sent_on = ?, tracking_ref = ?, proof_ref = ?, postage_cents = ?,"
            " updated_at = ? WHERE id = ?",
            (
                sent_by_staff_id,
                day.isoformat(),
                tracking,
                proof_ref or helpers.row_text(dispatch, "proof_ref"),
                postage,
                helpers.now_iso(),
                dispatch_id,
            ),
        )
        helpers.audit(conn, actor, "post.dispatch_send", "mail_dispatches", dispatch_id, "")
        return dispatch_detail(conn, dispatch_id, as_of=day)


def record_outcome(
    store: Store, actor: str, dispatch_id: int, *, outcome: str, on: object = None, reason: str = ""
) -> entries.Record:
    """Record delivered, returned or lost for a sent dispatch."""
    actor, outcome, day, reason = helpers.transition_inputs(
        actor, outcome, ("delivered", "returned", "lost"), on, reason, "outcome/on/reason:500"
    )
    validation.require_not_future(day, "on")
    if outcome in ("returned", "lost") and not reason:
        raise ValidationError(f"a {outcome} dispatch needs a reason")
    with store.write() as conn:
        dispatch = helpers.get_row(conn, "mail_dispatches", dispatch_id)
        if dispatch["status"] != "sent":
            raise StateError(f"mail dispatch {dispatch_id} is {dispatch['status']}")
        if dispatch["sent_on"] and day.isoformat() < helpers.row_text(dispatch, "sent_on"):
            raise ValidationError("outcome date cannot be before sent_on")
        history.remember(conn, "mail_dispatches", dispatch, day)
        conn.execute(
            "UPDATE mail_dispatches SET status = ?, delivered_on = ?,"
            " return_reason = ?, updated_at = ? WHERE id = ?",
            (
                outcome,
                day.isoformat() if outcome == "delivered" else None,
                reason,
                helpers.now_iso(),
                dispatch_id,
            ),
        )
        helpers.audit(conn, actor, f"post.dispatch_{outcome}", "mail_dispatches", dispatch_id, "")
        return dispatch_detail(conn, dispatch_id, as_of=day)


def _cancel_dispatch_body(
    conn: entries.Conn, dispatch: entries.Record, dispatch_id: int, reason: str
) -> tuple[entries.Record, str]:
    if dispatch["status"] != "prepared":
        raise StateError(f"mail dispatch {dispatch_id} is {dispatch['status']}")
    history.remember(conn, "mail_dispatches", dispatch)
    return {"status": "cancelled", "return_reason": reason}, ""


cancel_dispatch = listing.cancel_maker(
    "mail_dispatches", "post.dispatch_cancel", dispatch_detail, _cancel_dispatch_body
)


list_dispatches = listing.detail_lister(
    "mail_dispatches|id|status:str? service:str? as_of:object",
    dispatch_detail,
    ("choice:status;choice:service;day", STATUSES, SERVICES),
)


def _post_report_body(store: Store, day: date) -> entries.Record:
    dispatches = list_dispatches(store, as_of=day)
    # Report entries omit tracking/proof references and reasons.
    rows = helpers.project_all(
        dispatches,
        "dispatch_id=id code kind service status postage_cents sent_on "
        "expected_delivery_on delivered_on delivery_overdue",
    )
    by_service: dict[str, dict[str, int]] = {}
    for entry in rows:
        if entry["status"] == "cancelled":
            continue
        bucket = by_service.setdefault(
            helpers.row_text(entry, "service"), {"dispatches": 0, "postage_cents": 0}
        )
        bucket["dispatches"] += 1
        if entry["status"] != "prepared":
            bucket["postage_cents"] += helpers.row_int(entry, "postage_cents")
    return {
        "as_of": day.isoformat(),
        "dispatches": rows,
        "delivery_overdue": helpers.flagged(rows, "delivery_overdue"),
        "by_service": by_service,
        "franking_balance_cents": franking_balance_cents(store.conn, day),
        "totals": {
            "dispatches": len(rows),
            "prepared": helpers.status_count(rows, "prepared"),
            "sent": helpers.status_count(rows, "sent"),
            "delivered": helpers.status_count(rows, "delivered"),
            "returned": helpers.status_count(rows, "returned"),
            "lost": helpers.status_count(rows, "lost"),
            "delivery_overdue": helpers.count(rows, "delivery_overdue"),
            "postage_cents": sum(
                helpers.row_int(e, "postage_cents")
                for e in rows
                if e["status"] not in ("prepared", "cancelled")
            ),
        },
    }


post_report = listing.report_maker(_post_report_body)
