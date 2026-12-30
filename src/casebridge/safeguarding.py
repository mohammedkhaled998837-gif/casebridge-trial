"""Safeguarding incident logging (administrative, restricted).

Records that a concern was raised, who owns it, what immediate
administrative action was taken, and whether it was referred
externally. It is a routing and accountability log, not a case
assessment and not legal advice. Because entries are sensitive,
reading or changing them requires an authorised staff member
(supervisor or coordinator role) named on every call, every access
is audit-logged, and aggregate reporting exposes counts only —
never summaries, categories per person, or references.
"""

from datetime import date
from typing import Any

from . import helpers, listing, validation
from .entries import Conn, OptText, Record, Row, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store

AUTHORISED_ROLES = validation.LEAD_ROLES
OPEN_STATUSES = ("reported", "triaged", "investigating", "action_plan")


def _require_authorised(conn: Conn, staff_id: int) -> Row:
    staff = helpers.get_row(conn, "staff", staff_id)
    if not staff["active"]:
        raise RuleError(f"staff {staff_id} is inactive")
    if staff["role"] not in AUTHORISED_ROLES:
        raise RuleError(
            f"staff {staff_id} ({staff['role']}) is not authorised for safeguarding records;"
            f" requires one of: {', '.join(AUTHORISED_ROLES)}"
        )
    return staff


def log_incident(
    store: Store,
    actor: str,
    *,
    as_staff_id: int,
    category: str,
    summary: str,
    reported_on: object,
    severity: str,
    due_on: object,
    reported_by: int | None = None,
    assigned_to: int | None = None,
    matter_id: int | None = None,
    location_id: int | None = None,
    session_id: int | None = None,
    immediate_action: str = "",
) -> Record:
    """Log a concern; severity and due date are the clinic's choices.

    No source sets a response window by severity, so the program
    invents neither the severity nor the due date: both are required
    on every call, exactly as the clinic's safeguarding policy sets
    them.
    """
    actor = helpers.require_actor(actor)
    category = validation.require_choice(category, "category", validation.SAFEGUARDING_CATEGORIES)
    severity, summary = helpers.choice_text(
        severity, "severity", validation.SAFEGUARDING_SEVERITIES, summary, "summary", max_len=2000
    )
    reported = validation.require_not_future(
        validation.parse_date(reported_on, "reported_on"), "reported_on"
    )
    due = validation.parse_date(due_on, "due_on")
    if due < reported:
        raise ValidationError("due_on must not be before reported_on")
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        reporter = reported_by if reported_by is not None else as_staff_id
        helpers.get_row(conn, "staff", reporter)
        if assigned_to is not None:
            _require_authorised(conn, assigned_to)
        helpers.check_ref(conn, "matters", matter_id)
        helpers.check_ref(conn, "outreach_locations", location_id)
        helpers.check_ref(conn, "clinic_sessions", session_id)
        incident_id = helpers.insert_fields(
            conn,
            "safeguarding_incidents",
            reference="PENDING",
            category=category,
            severity=severity,
            reported_on=reported.isoformat(),
            reported_by=reporter,
            assigned_to=assigned_to,
            matter_id=matter_id,
            location_id=location_id,
            session_id=session_id,
            summary=summary,
            immediate_action=validation.optional_text(
                immediate_action, "immediate_action", max_len=2000
            ),
            due_on=due.isoformat(),
        )
        reference = f"SG-{reported.year}-{incident_id:04d}"
        conn.execute(
            "UPDATE safeguarding_incidents SET reference = ? WHERE id = ?", (reference, incident_id)
        )
        # Audit detail carries no summary text.
        helpers.audit(
            conn, actor, "safeguarding.log", "safeguarding_incidents", incident_id, reference
        )
        return helpers.row_dict(helpers.get_row(conn, "safeguarding_incidents", incident_id))


def get_incident(store: Store, actor: str, incident_id: int, *, as_staff_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        incident = helpers.row_dict(helpers.get_row(conn, "safeguarding_incidents", incident_id))
        helpers.audit(
            conn,
            actor,
            "safeguarding.view",
            "safeguarding_incidents",
            incident_id,
            f"as_staff={as_staff_id}",
        )
        return incident


def list_incidents(
    store: Store,
    actor: str,
    *,
    as_staff_id: int,
    status: OptText = None,
    severity: OptText = None,
    assigned_to: int | None = None,
) -> list[Record]:
    actor = helpers.require_actor(actor)
    clauses: StrList = []
    params: list[Any] = []
    if status is not None:
        clauses.append("status = ?")
        params.append(validation.require_choice(status, "status", validation.SAFEGUARDING_STATUSES))
    if severity is not None:
        clauses.append("severity = ?")
        params.append(
            validation.require_choice(severity, "severity", validation.SAFEGUARDING_SEVERITIES)
        )
    if assigned_to is not None:
        clauses.append("assigned_to = ?")
        params.append(assigned_to)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        rows = conn.execute(
            f"SELECT * FROM safeguarding_incidents {where} ORDER BY reported_on, id", params
        ).fetchall()
        helpers.audit(
            conn,
            actor,
            "safeguarding.list",
            "safeguarding_incidents",
            0,
            f"as_staff={as_staff_id} rows={len(rows)}",
        )
        return helpers.rows_dict(rows)


def transition_incident(
    store: Store,
    actor: str,
    incident_id: int,
    *,
    as_staff_id: int,
    to_status: str,
    assigned_to: int | None = None,
    external_referral_on: object = None,
    outcome: str = "",
    closed_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "to_status", validation.SAFEGUARDING_STATUSES)
    allowed = {
        "reported": {"triaged", "investigating", "closed"},
        "triaged": {"investigating", "action_plan", "closed"},
        "investigating": {"action_plan", "closed"},
        "action_plan": {"closed"},
        "closed": set(),
    }
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        incident = helpers.get_row(conn, "safeguarding_incidents", incident_id)
        if to_status not in allowed[incident["status"]]:
            raise StateError(
                f"safeguarding incident {incident_id} cannot move"
                f" {incident['status']} -> {to_status}"
            )
        owner = assigned_to if assigned_to is not None else incident["assigned_to"]
        if to_status != "closed" and owner is None:
            raise RuleError("an authorised assigned_to owner is required before triage")
        if assigned_to is not None:
            _require_authorised(conn, assigned_to)
        reported_on = str(incident["reported_on"])
        referral_on = incident["external_referral_on"]
        referral = incident["external_referral"]
        if external_referral_on is not None:
            referral_day = validation.require_not_future(
                validation.parse_date(external_referral_on, "external_referral_on"),
                "external_referral_on",
            )
            if referral_day.isoformat() < reported_on:
                raise ValidationError(
                    f"external_referral_on {referral_day} is before reported_on {reported_on}"
                )
            referral_on = referral_day.isoformat()
            referral = 1
        closed = incident["closed_on"]
        outcome_value = incident["outcome"]
        if to_status == "closed":
            outcome_value = validation.require_choice(
                outcome, "outcome", validation.SAFEGUARDING_OUTCOMES
            )
            closed = (
                validation.require_not_future(
                    validation.parse_date(closed_on, "closed_on"), "closed_on"
                ).isoformat()
                if closed_on is not None
                else date.today().isoformat()
            )
            if closed < reported_on:
                raise ValidationError(f"closed_on {closed} is before reported_on {reported_on}")
            if referral_on is not None and closed < str(referral_on):
                raise ValidationError(
                    f"closed_on {closed} is before external_referral_on {referral_on}"
                )
            if outcome_value == "referred_external" and not referral:
                raise RuleError("outcome referred_external requires an external referral date")
        helpers.update_fields(
            conn,
            "safeguarding_incidents",
            incident_id,
            status=to_status,
            assigned_to=owner,
            external_referral=referral,
            external_referral_on=referral_on,
            outcome=outcome_value,
            closed_on=closed,
            immediate_action=helpers.keep_empty(
                validation.optional_text(note, "note", max_len=2000)
            ),
        )
        helpers.audit(
            conn,
            actor,
            "safeguarding.transition",
            "safeguarding_incidents",
            incident_id,
            f"{incident['reference']} -> {to_status}",
        )
        return helpers.row_dict(helpers.get_row(conn, "safeguarding_incidents", incident_id))


def _safeguarding_report_body(store: Store, day: date) -> Record:
    """Aggregate counts only; safe for board/funder reporting."""
    conn = store.conn
    by_status = helpers.group_counts(conn, "status", "safeguarding_incidents")
    open_by_severity = helpers.group_counts(
        conn, "severity", "safeguarding_incidents WHERE status != 'closed'"
    )
    overdue = helpers.row_count(
        conn,
        "safeguarding_incidents WHERE status != 'closed' AND due_on IS NOT NULL AND due_on < ?",
        (day.isoformat(),),
    )
    unassigned = helpers.row_count(
        conn, "safeguarding_incidents WHERE status != 'closed' AND assigned_to IS NULL"
    )
    external = helpers.row_count(conn, "safeguarding_incidents WHERE external_referral = 1")
    return {
        "as_of": day.isoformat(),
        "by_status": by_status,
        "open_by_severity": open_by_severity,
        "overdue_open": overdue,
        "unassigned_open": unassigned,
        "external_referrals": external,
    }


safeguarding_report = listing.report_maker(_safeguarding_report_body)


def escalations(
    store: Store, actor: str, *, as_staff_id: int, as_of: object = None
) -> list[Record]:
    """Open incidents needing escalation, authorised staff only.

    Returns routing fields (reference, severity, status, due date,
    owner) without summaries, ordered most urgent first.
    """
    actor = helpers.require_actor(actor)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        rows = conn.execute(
            "SELECT id, reference, category, severity, status, reported_on, assigned_to,"
            " due_on FROM safeguarding_incidents WHERE status != 'closed'"
            " AND (assigned_to IS NULL OR due_on < ?"
            " OR severity IN ('high', 'critical'))"
            " ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1"
            " WHEN 'medium' THEN 2 ELSE 3 END, due_on IS NULL, due_on, id",
            (day.isoformat(),),
        ).fetchall()
        helpers.audit(
            conn,
            actor,
            "safeguarding.escalations",
            "safeguarding_incidents",
            0,
            f"as_staff={as_staff_id} rows={len(rows)}",
        )
        result = helpers.rows_dict(rows)
        for row in result:
            row["overdue"] = bool(row["due_on"] and row["due_on"] < day.isoformat())
            row["unassigned"] = row["assigned_to"] is None
        return result


def assign_incident(
    store: Store,
    actor: str,
    incident_id: int,
    *,
    as_staff_id: int,
    assigned_to: int,
    due_on: object = None,
) -> Record:
    """Reassign an open incident to another authorised owner."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        _require_authorised(conn, as_staff_id)
        _require_authorised(conn, assigned_to)
        incident = helpers.get_row(conn, "safeguarding_incidents", incident_id)
        if incident["status"] == "closed":
            raise StateError(f"safeguarding incident {incident_id} is closed")
        due = (
            validation.parse_date(due_on, "due_on").isoformat()
            if due_on is not None
            else incident["due_on"]
        )
        helpers.update_fields(
            conn, "safeguarding_incidents", incident_id, assigned_to=assigned_to, due_on=due
        )
        helpers.audit(
            conn,
            actor,
            "safeguarding.assign",
            "safeguarding_incidents",
            incident_id,
            f"{incident['reference']} -> staff {assigned_to}",
        )
        return helpers.row_dict(helpers.get_row(conn, "safeguarding_incidents", incident_id))
