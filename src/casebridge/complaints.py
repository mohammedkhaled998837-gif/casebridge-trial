"""Complaints handling: acknowledgement/response targets and learning.

Operations only. A complaint records dissatisfaction with the service
and how the clinic handled it; it is not a finding about any case and
never feeds screening or matter decisions. The handler must not be
the lead on a linked matter, so the person complained about (or their
casework) is not marking their own homework. Safeguarding concerns
belong in the restricted safeguarding log, not here.
"""

from datetime import date, timedelta
from statistics import median

from . import helpers, listing, validation
from .entries import Conn, Counts, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

CATEGORIES = ("service", "communication", "delay", "staff_conduct", "accessibility", "other")
CHANNELS = ("in_person", "phone", "email", "letter", "online", "via_advocate")
SEVERITIES = validation.SEVERITIES_3
STATUSES = ("received", "acknowledged", "investigating", "responded", "escalated", "closed")
OUTCOMES = ("upheld", "partly_upheld", "not_upheld", "resolved_informally", "withdrawn")
ACTION_STATUSES = ("open", "in_progress", "done", "dropped")
OPEN_STATUSES = ("received", "acknowledged", "investigating", "escalated")

_TRANSITIONS = {
    "received": ("acknowledged", "investigating", "escalated", "closed"),
    "acknowledged": ("investigating", "responded", "escalated", "closed"),
    "investigating": ("responded", "escalated", "closed"),
    "responded": ("closed", "escalated"),
    "escalated": ("investigating", "responded", "closed"),
    "closed": (),
}


def _present_complaint_as_of(complaint: Record, day: date) -> Record:
    """The complaint as it stood on ``day``, from its dated milestones.

    Acknowledgement, response and closure each carry their day, so a
    step taken after the day has not happened in that day's view: the
    complaint is open again, its outcome and response are not shown,
    and the overdue flags follow. Investigating and escalated carry
    no day of their own, so they keep their recorded status unless a
    dated milestone after the day proves an earlier one.
    """
    shown = dict(complaint)
    acknowledged = complaint["acknowledged_on"]
    responded = complaint["responded_on"]
    closed = complaint["closed_on"]
    if acknowledged and str(acknowledged) > day.isoformat():
        shown["acknowledged_on"] = None
    if responded and str(responded) > day.isoformat():
        shown["responded_on"] = None
        shown["response_summary"] = ""
        shown["outcome"] = ""
    if closed and str(closed) > day.isoformat():
        shown["closed_on"] = None
        if not shown["responded_on"]:
            shown["outcome"] = ""
            shown["response_summary"] = ""
    if shown["closed_on"]:
        shown["status"] = "closed"
    elif closed and str(closed) > day.isoformat():
        shown["status"] = "responded" if shown["responded_on"] else "acknowledged"
        if not shown["acknowledged_on"]:
            shown["status"] = "received"
    elif responded and str(responded) > day.isoformat():
        shown["status"] = "acknowledged" if shown["acknowledged_on"] else "received"
    elif acknowledged and str(acknowledged) > day.isoformat():
        shown["status"] = "received"
    return shown


def _present_action_as_of(action: Record, day: date) -> Record:
    shown = dict(action)
    completed = action["completed_on"]
    if completed and str(completed) > day.isoformat():
        shown["status"] = "open"
        shown["completed_on"] = None
        shown["evidence"] = ""
    return shown


def complaint_detail(conn: Conn, complaint_id: int, *, as_of: date | None = None) -> Record:
    day = as_of or date.today()
    complaint = _present_complaint_as_of(
        helpers.row_dict(helpers.get_row(conn, "complaints", complaint_id)), day
    )
    received = date.fromisoformat(helpers.row_text(complaint, "received_on"))
    complaint["ack_due_on"] = (
        received + timedelta(days=helpers.row_int(complaint, "ack_target_days"))
    ).isoformat()
    complaint["response_due_on"] = (
        received + timedelta(days=helpers.row_int(complaint, "response_target_days"))
    ).isoformat()
    complaint["ack_overdue"] = bool(
        complaint["status"] in OPEN_STATUSES
        and not complaint["acknowledged_on"]
        and day.isoformat() > complaint["ack_due_on"]
    )
    complaint["response_overdue"] = bool(
        complaint["status"] in OPEN_STATUSES
        and not complaint["responded_on"]
        and day.isoformat() > complaint["response_due_on"]
    )
    complaint["days_open"] = (day - received).days
    complaint["actions"] = [
        _present_action_as_of(action, day)
        for action in helpers.select_rows(
            conn, "complaint_actions WHERE complaint_id = ? ORDER BY due_on, id", (complaint_id,)
        )
    ]
    return complaint


def _check_handler(conn: Conn, handler_staff_id: int, matter_id: int | None) -> None:
    handler = helpers.get_row(conn, "staff", handler_staff_id)
    if not handler["active"]:
        raise RuleError(f"staff {handler_staff_id} is inactive")
    if matter_id is not None:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["lead_staff_id"] == handler_staff_id:
            raise RuleError(
                "complaint handler cannot be the lead on the linked matter;"
                " assign someone independent"
            )


def add_complaint(
    store: Store,
    actor: str,
    *,
    summary: str,
    received_on: object = None,
    person_id: int | None = None,
    matter_id: int | None = None,
    category: str = "service",
    channel: str = "in_person",
    severity: str = "medium",
    ack_target_days: int,
    response_target_days: int,
    handler_staff_id: int | None = None,
) -> Record:
    actor, summary = helpers.actor_text(actor, summary, "summary", 2000)
    received = validation.require_not_future(
        validation.parse_date(received_on, "received_on")
        if received_on is not None
        else date.today(),
        "received_on",
    )
    category = validation.require_choice(category, "category", CATEGORIES)
    channel = validation.require_choice(channel, "channel", CHANNELS)
    severity = validation.require_choice(severity, "severity", SEVERITIES)
    ack_target_days, response_target_days = helpers.int_pair(
        ack_target_days,
        "ack_target_days",
        0,
        90,
        response_target_days,
        "response_target_days",
        1,
        365,
    )
    helpers.require_order(
        response_target_days,
        ack_target_days,
        "response_target_days cannot be before ack_target_days",
    )
    with store.write() as conn:
        helpers.check_ref(conn, "persons", person_id)
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if person_id is not None and helpers.row_int(matter, "person_id") != person_id:
                raise RuleError("person_id does not match the linked matter's client")
            person_id = helpers.row_int(matter, "person_id") if person_id is None else person_id
        if handler_staff_id is not None:
            _check_handler(conn, handler_staff_id, matter_id)
        complaint_id = helpers.insert_audited(
            conn,
            actor,
            "complaints",
            "complaint.add",
            person_id=person_id,
            matter_id=matter_id,
            category=category,
            channel=channel,
            severity=severity,
            summary=summary,
            received_on=received,
            ack_target_days=ack_target_days,
            response_target_days=response_target_days,
            handler_staff_id=handler_staff_id,
            audit_detail=category,
        )
        return complaint_detail(conn, complaint_id, as_of=received)


def _assign_handler_body(
    conn: Conn, complaint: Record, complaint_id: int, handler_staff_id: int
) -> tuple[Record, str]:
    if complaint["status"] == "closed":
        raise StateError(f"complaint {complaint_id} is closed")
    matter_id = helpers.row_int(complaint, "matter_id") if complaint["matter_id"] else None
    _check_handler(conn, handler_staff_id, matter_id)
    return {"handler_staff_id": handler_staff_id}, f"handler={handler_staff_id}"


assign_handler = listing.assign_maker(
    "complaints", "complaint.assign", complaint_detail, _assign_handler_body
)


def transition_complaint(
    store: Store,
    actor: str,
    complaint_id: int,
    *,
    to_status: str,
    on: object = None,
    response_summary: str = "",
    outcome: str = "",
) -> Record:
    actor, to_status, day, response_summary = helpers.transition_inputs(
        actor, to_status, STATUSES, on, response_summary, "status/on/response_summary:2000"
    )
    validation.require_not_future(day, "on")
    outcome = validation.optional_text(outcome, "outcome", max_len=50)
    if outcome:
        outcome = validation.require_choice(outcome, "outcome", OUTCOMES)
    with store.write() as conn:
        complaint = helpers.get_row(conn, "complaints", complaint_id)
        current = helpers.row_text(complaint, "status")
        if to_status not in _TRANSITIONS[current]:
            raise StateError(f"complaint {complaint_id} is {current}; cannot move to {to_status}")
        acknowledged_on = complaint["acknowledged_on"]
        responded_on = complaint["responded_on"]
        stored_response = complaint["response_summary"]
        stored_outcome = complaint["outcome"]
        closed_on = complaint["closed_on"]
        if to_status == "acknowledged" and not acknowledged_on:
            acknowledged_on = day.isoformat()
        if to_status == "responded":
            if not response_summary and not stored_response:
                raise ValidationError("response_summary is required when responding")
            if not outcome and not stored_outcome:
                raise ValidationError("outcome is required when responding")
            responded_on = day.isoformat()
            stored_response = response_summary or stored_response
            stored_outcome = outcome or stored_outcome
            acknowledged_on = acknowledged_on or day.isoformat()
        if to_status == "closed":
            final_outcome = outcome or stored_outcome
            if not final_outcome:
                raise ValidationError(
                    "outcome is required to close a complaint"
                    " (use withdrawn if the complainant withdrew it)"
                )
            if final_outcome != "withdrawn" and not (responded_on or response_summary):
                raise RuleError("complaint cannot close before a response is recorded")
            stored_outcome = final_outcome
            stored_response = response_summary or stored_response
            responded_on = responded_on or (day.isoformat() if response_summary else None)
            closed_on = day.isoformat()
            open_actions = helpers.row_count(
                conn,
                "complaint_actions WHERE complaint_id = ? AND status IN ('open', 'in_progress')",
                (complaint_id,),
            )
            if open_actions:
                raise RuleError(
                    f"complaint {complaint_id} has {open_actions} open learning action(s);"
                    " finish or drop them before closing"
                )
        helpers.update_audited(
            conn,
            actor,
            "complaints",
            complaint_id,
            "complaint.transition",
            status=to_status,
            acknowledged_on=acknowledged_on,
            responded_on=responded_on,
            response_summary=stored_response,
            outcome=stored_outcome,
            closed_on=closed_on,
            audit_detail=to_status,
        )
        return complaint_detail(conn, complaint_id, as_of=day)


def add_action(
    store: Store,
    actor: str,
    *,
    complaint_id: int,
    title: str,
    owner_staff_id: int | None = None,
    due_on: object = None,
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    with store.write() as conn:
        complaint = helpers.get_row(conn, "complaints", complaint_id)
        if complaint["status"] == "closed":
            raise StateError(f"complaint {complaint_id} is closed")
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            if not owner["active"]:
                raise RuleError(f"staff {owner_staff_id} is inactive")
        return helpers.insert_row(
            conn,
            actor,
            "complaint_actions",
            "complaint.action_add",
            complaint_id=complaint_id,
            title=title,
            owner_staff_id=owner_staff_id,
            due_on=due if due else None,
            audit_detail=title,
        )


def resolve_action(
    store: Store,
    actor: str,
    action_id: int,
    *,
    to_status: str,
    evidence: str = "",
    on: object = None,
) -> Record:
    actor, to_status, evidence = helpers.actor_choice_note(
        actor,
        to_status,
        "status",
        ("in_progress", "done", "dropped"),
        evidence,
        note_field="evidence",
    )
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    if to_status == "done" and not evidence:
        raise ValidationError("evidence is required to mark a learning action done")
    with store.write() as conn:
        action = helpers.get_row(conn, "complaint_actions", action_id)
        if action["status"] in ("done", "dropped"):
            raise StateError(f"complaint action {action_id} is already {action['status']}")
        return helpers.update_row(
            conn,
            actor,
            "complaint_actions",
            action_id,
            "complaint.action_resolve",
            status=to_status,
            evidence=evidence or action["evidence"],
            completed_on=day if to_status in ("done", "dropped") else None,
            audit_detail=to_status,
        )


def list_complaints(
    store: Store, *, status: str | None = None, as_of: object = None
) -> list[Record]:
    """Complaints received by the as-of day, in that day's status.

    The status filter matches the status the complaint had on the
    day, so a complaint closed in April still lists as open in
    March; a complaint received after the day is not in the list.
    """
    if status is not None:
        status = validation.require_choice(status, "status", STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = store.conn.execute(
        "SELECT id FROM complaints WHERE received_on <= ? ORDER BY received_on, id",
        (day.isoformat(),),
    ).fetchall()
    complaints = [complaint_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        complaints = [complaint for complaint in complaints if complaint["status"] == status]
    return complaints


def _complaints_report_body(store: Store, day: date) -> Record:
    complaints = list_complaints(store, as_of=day)
    by_category: Counts = {}
    by_outcome: Counts = {}
    response_days: list[int] = []
    ack_days: list[int] = []
    for complaint in complaints:
        by_category[helpers.row_text(complaint, "category")] = (
            by_category.get(helpers.row_text(complaint, "category"), 0) + 1
        )
        if complaint["outcome"]:
            by_outcome[helpers.row_text(complaint, "outcome")] = (
                by_outcome.get(helpers.row_text(complaint, "outcome"), 0) + 1
            )
        received = date.fromisoformat(helpers.row_text(complaint, "received_on"))
        if complaint["responded_on"]:
            response_days.append(
                (date.fromisoformat(helpers.row_text(complaint, "responded_on")) - received).days
            )
        if complaint["acknowledged_on"]:
            ack_days.append(
                (date.fromisoformat(helpers.row_text(complaint, "acknowledged_on")) - received).days
            )
    overdue_actions = [
        _present_action_as_of(action, day)
        for action in helpers.rows_dict(
            store.conn.execute(
                "SELECT complaint_actions.* FROM complaint_actions"
                " JOIN complaints ON complaints.id = complaint_actions.complaint_id"
                " WHERE complaints.received_on <= ?"
                " AND complaint_actions.due_on IS NOT NULL"
                " AND complaint_actions.due_on < ?"
                " AND (complaint_actions.completed_on IS NULL"
                " OR complaint_actions.completed_on > ?)"
                " ORDER BY complaint_actions.due_on, complaint_actions.id",
                (day.isoformat(), day.isoformat(), day.isoformat()),
            ).fetchall()
        )
    ]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "complaints": len(complaints),
            "open": sum(1 for c in complaints if c["status"] in OPEN_STATUSES),
            "closed": helpers.status_count(complaints, "closed"),
            **helpers.flag_totals(complaints, "ack_overdue response_overdue"),
            "unassigned_open": sum(
                1 for c in complaints if c["status"] in OPEN_STATUSES and not c["handler_staff_id"]
            ),
            "overdue_actions": len(overdue_actions),
        },
        "by_category": by_category,
        "by_outcome": by_outcome,
        "median_days_to_acknowledge": median(ack_days) if ack_days else None,
        "median_days_to_respond": median(response_days) if response_days else None,
        "ack_overdue": helpers.flagged(complaints, "ack_overdue"),
        "response_overdue": helpers.flagged(complaints, "response_overdue"),
        "overdue_actions": overdue_actions,
    }


complaints_report = listing.report_maker(_complaints_report_body)
