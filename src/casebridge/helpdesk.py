"""Internal IT helpdesk tickets for clinic staff.

Operations only. A ticket is reported by staff, optionally against
a registered IT system, with a category and priority the clinic
chooses; its due date is the clinic's own response target, required
on every ticket and never derived from an invented SLA table.
Tickets move open -> in_progress/waiting -> resolved -> closed, can
be cancelled with a resolution note, and a resolved ticket can be
reopened which clears its resolution. Updates are an append-only
log. Subject, detail, resolution and update bodies never export or
appear in reports; only codes, categories and timing do.
"""

from datetime import date

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

CATEGORIES = ("hardware", "software", "access", "network", "printing", "other")
PRIORITIES = ("low", "normal", "high", "critical")
STATUSES = ("open", "in_progress", "waiting", "resolved", "closed", "cancelled")
OPEN_STATUSES = ("open", "in_progress", "waiting")
UPDATE_KINDS = ("comment", "work_note", "requester_reply")


def _ticket_flags(conn: Conn, ticket: Record, day: date, ticket_id: int) -> None:
    ticket["overdue"] = bool(
        ticket["status"] in OPEN_STATUSES and helpers.row_text(ticket, "due_on") < day.isoformat()
    )
    ticket.update(
        age_days=(day - validation.parse_date(ticket["opened_on"], "opened_on")).days,
        updates=helpers.row_count(conn, "helpdesk_updates WHERE ticket_id = ?", (ticket_id,)),
    )


ticket_detail = listing.detail_maker("helpdesk_tickets", _ticket_flags, id_name="ticket_id")


def add_ticket(
    store: Store,
    actor: str,
    *,
    code: str,
    reported_by_staff_id: int,
    subject: str,
    category: str,
    priority: str,
    opened_on: object,
    due_on: object,
    detail: str = "",
    assignee_staff_id: int | None = None,
    it_system_id: int | None = None,
) -> Record:
    """Raise a ticket; category, priority and dates are clinic choices."""
    actor, code = helpers.actor_code(actor, code)
    subject = validation.require_text(subject, "subject")
    category = validation.require_choice(category, "category", CATEGORIES)
    priority = validation.require_choice(priority, "priority", PRIORITIES)
    detail = validation.optional_text(detail, "detail")
    opened = validation.require_not_future(
        validation.parse_date(opened_on, "opened_on"), "opened_on"
    )
    due = validation.parse_date(due_on, "due_on")
    helpers.require_order(due, opened, "due_on cannot be before opened_on")
    with store.write() as conn:
        helpers.active_staff(conn, reported_by_staff_id)
        if assignee_staff_id is not None:
            helpers.active_staff(conn, assignee_staff_id)
        helpers.check_ref(conn, "it_systems", it_system_id)
        if conn.execute("SELECT id FROM helpdesk_tickets WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"helpdesk ticket {code} already exists")
        status = "in_progress" if assignee_staff_id is not None else "open"
        ticket_id = helpers.insert_audited(
            conn,
            actor,
            "helpdesk_tickets",
            "helpdesk.ticket_add",
            "code reported_by_staff_id assignee_staff_id it_system_id category "
            "priority subject detail status opened_on due_on",
            (
                code,
                reported_by_staff_id,
                assignee_staff_id,
                it_system_id,
                category,
                priority,
                subject,
                detail,
                status,
                opened,
                due,
            ),
            audit_detail=code,
        )
        return ticket_detail(conn, ticket_id, as_of=opened)


def _assign_ticket_body(
    conn: Conn, ticket: Record, ticket_id: int, assignee_staff_id: int
) -> tuple[Record, str]:
    if ticket["status"] not in OPEN_STATUSES:
        raise StateError(f"helpdesk ticket {ticket_id} is {ticket['status']}")
    helpers.active_staff(conn, assignee_staff_id)
    status = "in_progress" if ticket["status"] == "open" else ticket["status"]
    return {"assignee_staff_id": assignee_staff_id, "status": status}, ""


assign_ticket = listing.assign_maker(
    "helpdesk_tickets", "helpdesk.assign", ticket_detail, _assign_ticket_body
)


def set_ticket_status(
    store: Store,
    actor: str,
    ticket_id: int,
    *,
    status: str,
    on: object = None,
    resolution: str = "",
) -> Record:
    """Move a ticket; resolve/cancel need a resolution, reopen clears it."""
    actor, status = helpers.actor_choice(actor, status, "status", STATUSES)
    resolution = validation.optional_text(resolution, "resolution")
    day = (
        validation.require_not_future(validation.parse_date(on, "on"), "on")
        if on is not None
        else date.today()
    )
    allowed: dict[str, tuple[str, ...]] = {
        "open": ("in_progress", "waiting", "resolved", "cancelled"),
        "in_progress": ("waiting", "open", "resolved", "cancelled"),
        "waiting": ("in_progress", "open", "resolved", "cancelled"),
        "resolved": ("closed", "open"),
        "closed": (),
        "cancelled": (),
    }
    with store.write() as conn:
        ticket = helpers.get_row(conn, "helpdesk_tickets", ticket_id)
        current = helpers.row_text(ticket, "status")
        if status not in allowed[current]:
            raise StateError(f"helpdesk ticket cannot move {current} -> {status}")
        helpers.require_order(day, ticket["opened_on"], "on cannot be before opened_on")
        if status in ("resolved", "cancelled") and not resolution:
            raise ValidationError(f"a {status} ticket needs a resolution note")
        if status == "resolved" and ticket["assignee_staff_id"] is None:
            raise RuleError("assign the ticket before resolving it")
        resolved_on = ticket["resolved_on"]
        closed_on = ticket["closed_on"]
        stored_resolution = ticket["resolution"]
        if status == "resolved":
            resolved_on, stored_resolution = day.isoformat(), resolution
        elif status == "cancelled":
            closed_on, stored_resolution = day.isoformat(), resolution
        elif status == "closed":
            closed_on = day.isoformat()
            if resolution:
                stored_resolution = resolution
        elif current == "resolved" and status == "open":
            resolved_on, stored_resolution = None, ""
        helpers.update_audited(
            conn,
            actor,
            "helpdesk_tickets",
            ticket_id,
            f"helpdesk.{status}",
            "status resolved_on resolution closed_on",
            (status, resolved_on, stored_resolution, closed_on),
        )
        return ticket_detail(conn, ticket_id, as_of=day)


def escalate_ticket(
    store: Store, actor: str, ticket_id: int, *, priority: str, due_on: object, on: object = None
) -> Record:
    """Raise priority to the clinic's new due date; it only ever tightens."""
    actor, priority, day = helpers.choice_day_inputs(actor, priority, PRIORITIES, on, "priority/on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        ticket = helpers.get_row(conn, "helpdesk_tickets", ticket_id)
        if ticket["status"] not in OPEN_STATUSES:
            raise StateError(f"helpdesk ticket {ticket_id} is {ticket['status']}")
        if PRIORITIES.index(priority) <= PRIORITIES.index(helpers.row_text(ticket, "priority")):
            raise ValidationError("escalation must raise the priority")
        candidate = validation.parse_date(due_on, "due_on")
        helpers.require_order(candidate, day, "due_on cannot be before the escalation day")
        if candidate.isoformat() > helpers.row_text(ticket, "due_on"):
            raise ValidationError(
                "escalation due_on must not be later than the current due date; "
                "the clinic's tightened date is required"
            )
        due = candidate.isoformat()
        helpers.update_audited(
            conn,
            actor,
            "helpdesk_tickets",
            ticket_id,
            "helpdesk.escalate",
            "priority due_on",
            (priority, due),
            audit_detail=priority,
        )
        return ticket_detail(conn, ticket_id, as_of=day)


def add_update(
    store: Store,
    actor: str,
    ticket_id: int,
    *,
    author_staff_id: int,
    body: str,
    kind: str = "comment",
    created_on: object = None,
) -> Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", UPDATE_KINDS)
    body = validation.require_text(body, "body", max_len=2000)
    day = (
        validation.require_not_future(validation.parse_date(created_on, "created_on"), "created_on")
        if created_on is not None
        else date.today()
    )
    with store.write() as conn:
        ticket = helpers.get_row(conn, "helpdesk_tickets", ticket_id)
        if ticket["status"] in ("closed", "cancelled"):
            raise StateError(f"helpdesk ticket {ticket_id} is {ticket['status']}")
        helpers.active_staff(conn, author_staff_id)
        helpers.require_order(day, ticket["opened_on"], "created_on cannot be before opened_on")
        return helpers.insert_row(
            conn,
            actor,
            "helpdesk_updates",
            "helpdesk.update",
            "ticket_id author_staff_id kind body created_on",
            (ticket_id, author_staff_id, kind, body, day),
            audit_detail=kind,
        )


def _present_ticket_as_of(ticket: Record, day: date) -> Record | None:
    """Stand a ticket on ``day`` from its dated movements.

    A ticket opened after the day was not there yet. One resolved,
    closed or cancelled after the day was still open on it (in
    progress when it has an assignee, since assignment is what moves
    an open ticket there), with no resolution or closing date shown.
    Waiting, escalation and reopening record no day of their own, so
    those stand as they are rather than inventing a day for them.
    """
    opened = validation.parse_date(ticket["opened_on"], "opened_on")
    if opened > day:
        return None
    entry = dict(ticket)
    resolved_on = entry.get("resolved_on")
    closed_on = entry.get("closed_on")
    if resolved_on and str(resolved_on) > day.isoformat():
        entry["status"] = "in_progress" if entry["assignee_staff_id"] is not None else "open"
        entry["resolved_on"] = None
        entry["closed_on"] = None
        if "resolution" in entry:
            entry["resolution"] = ""
    elif closed_on and str(closed_on) > day.isoformat():
        if entry["status"] == "closed":
            entry["status"] = "resolved"
        elif entry["status"] == "cancelled":
            entry["status"] = "in_progress" if entry["assignee_staff_id"] is not None else "open"
            if "resolution" in entry:
                entry["resolution"] = ""
        entry["closed_on"] = None
    entry["overdue"] = bool(
        entry["status"] in OPEN_STATUSES and helpers.row_text(entry, "due_on") < day.isoformat()
    )
    entry["age_days"] = (day - opened).days
    return entry


def list_tickets(
    store: Store,
    *,
    status: str | None = None,
    priority: str | None = None,
    assignee_staff_id: int | None = None,
    as_of: object = None,
) -> list[Record]:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    wanted = validation.require_choice(status, "status", STATUSES) if status is not None else None
    wanted_priority = (
        validation.require_choice(priority, "priority", PRIORITIES)
        if priority is not None
        else None
    )
    conn = store.conn
    helpers.check_ref(conn, "staff", assignee_staff_id)
    rows = helpers.query_dicts(
        conn,
        "SELECT id FROM helpdesk_tickets"
        " WHERE (? IS NULL OR priority = ?) AND (? IS NULL OR assignee_staff_id = ?)"
        " ORDER BY due_on, id",
        (wanted_priority, wanted_priority, assignee_staff_id, assignee_staff_id),
    )
    presented = []
    for row in rows:
        ticket = ticket_detail(conn, int(row["id"]), as_of=day)
        entry = _present_ticket_as_of(ticket, day)
        if entry is not None and (wanted is None or entry["status"] == wanted):
            presented.append(entry)
    return presented


list_updates = listing.row_lister(
    "helpdesk_updates|created_on, id|ticket_id:int!",
    "id, ticket_id, author_staff_id, kind, created_on",
    "parent_only:helpdesk_tickets:ticket_id;eq:ticket_id",
)


def _helpdesk_report_body(store: Store, day: date) -> Record:
    tickets = list_tickets(store, as_of=day)
    for ticket in tickets:
        ticket["updates"] = helpers.row_count(
            store.conn,
            "helpdesk_updates WHERE ticket_id = ? AND created_on <= ?",
            (ticket["id"], day.isoformat()),
        )
    entries = helpers.project_all(
        tickets,
        "ticket_id=id code category priority status reported_by_staff_id "
        "assignee_staff_id it_system_id opened_on due_on resolved_on closed_on overdue "
        "age_days updates",
    )
    open_entries = [e for e in entries if e["status"] in OPEN_STATUSES]
    resolved = helpers.flagged(entries, "resolved_on")
    resolution_days = [
        (
            validation.parse_date(e["resolved_on"], "resolved_on")
            - validation.parse_date(e["opened_on"], "opened_on")
        ).days
        for e in resolved
    ]
    by_category = helpers.group_entries(open_entries, "category")
    by_priority = helpers.group_entries(open_entries, "priority")
    unassigned = [e for e in open_entries if e["assignee_staff_id"] is None]
    return {
        "as_of": day.isoformat(),
        "tickets": entries,
        "overdue": helpers.flagged(entries, "overdue"),
        "unassigned": unassigned,
        "open_by_category": by_category,
        "open_by_priority": by_priority,
        "totals": {
            "tickets": len(entries),
            "open": len(open_entries),
            "overdue": helpers.count(entries, "overdue"),
            "unassigned": len(unassigned),
            **helpers.field_totals(entries, "status", "resolved closed cancelled"),
            "average_resolution_days": (
                round(sum(resolution_days) / len(resolution_days), 1) if resolution_days else None
            ),
            "resolved_within_sla": sum(
                1
                for e in resolved
                if helpers.row_text(e, "resolved_on") <= helpers.row_text(e, "due_on")
            ),
        },
    }


def helpdesk_report(store: Store, *, as_of: object = None) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    return _helpdesk_report_body(store, day)
