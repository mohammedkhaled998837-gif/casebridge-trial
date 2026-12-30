"""Staff absence and cover arrangements with handover items.

Operations only: this coordinates who covers clinic work while a
colleague is away. It stores no medical detail (kind is a coarse
administrative category) and makes no judgement about entitlement;
approval is recorded as a management decision by a named approver
who is never the person requesting the absence.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import ConflictError, RuleError, StateError, ValidationError
from .store import Store

ABSENCE_KINDS = ("annual", "sick", "training", "conference", "other")
ABSENCE_STATUSES = ("requested", "approved", "declined", "cancelled", "completed")
HANDOVER_STATUSES = ("open", "done", "waived")
APPROVER_ROLES = validation.LEAD_ROLES


def _impact(conn: entries.Conn, staff_id: int, starts: date, ends: date) -> entries.Record:
    matters = helpers.query_dicts(
        conn,
        "SELECT id, title, priority FROM matters WHERE lead_staff_id = ?"
        " AND status != 'closed' ORDER BY id",
        (staff_id,),
    )
    deadlines = helpers.query_dicts(
        conn,
        "SELECT d.id, d.matter_id, d.title, d.due_on FROM deadlines d"
        " JOIN matters m ON m.id = d.matter_id"
        " WHERE d.status = 'pending' AND d.due_on BETWEEN ? AND ?"
        " AND (d.owner_id = ? OR m.lead_staff_id = ?) ORDER BY d.due_on, d.id",
        (starts.isoformat(), ends.isoformat(), staff_id, staff_id),
    )
    appointments = helpers.row_count(
        conn,
        "appointments WHERE staff_id = ? AND status = 'scheduled'"
        " AND date(starts_at) BETWEEN ? AND ?",
        (staff_id, starts.isoformat(), ends.isoformat()),
    )
    return {
        "open_matters_led": matters,
        "deadlines_in_window": deadlines,
        "appointments_in_window": appointments,
    }


def absence_detail(
    conn: entries.Conn, absence_id: int, *, as_of: date | None = None
) -> entries.Record:
    absence = helpers.row_dict(helpers.get_row(conn, "staff_absences", absence_id))
    day = as_of or date.today()
    starts = date.fromisoformat(str(absence["starts_on"]))
    ends = date.fromisoformat(str(absence["ends_on"]))
    absence["days"] = (ends - starts).days + 1
    if absence["status"] == "approved":
        absence["phase"] = (
            "current" if starts <= day <= ends else "upcoming" if day < starts else "elapsed"
        )
    else:
        absence["phase"] = absence["status"]
    absence["impact"] = _impact(conn, int(absence["staff_id"]), starts, ends)
    items = helpers.select_rows(
        conn,
        "absence_handover_items WHERE absence_id = ? ORDER BY COALESCE(due_on, '9999-12-31'), id",
        (absence_id,),
    )
    absence["handover_items"] = items
    absence["handover_open"] = sum(1 for i in items if i["status"] == "open")
    return absence


def _check_cover(
    conn: entries.Conn,
    *,
    staff_id: int,
    cover_staff_id: int,
    starts: date,
    ends: date,
    exclude_absence_id: int | None = None,
) -> None:
    if cover_staff_id == staff_id:
        raise RuleError("cover cannot be the absent staff member")
    cover = helpers.get_row(conn, "staff", cover_staff_id)
    if not cover["active"]:
        raise RuleError(f"staff {cover_staff_id} is inactive and cannot cover")
    clash = helpers.first_row(
        conn,
        "SELECT id FROM staff_absences WHERE staff_id = ? AND status = 'approved'"
        " AND starts_on <= ? AND ends_on >= ? AND id != ?",
        (cover_staff_id, ends.isoformat(), starts.isoformat(), exclude_absence_id or -1),
    )
    if clash is not None:
        raise ConflictError(
            f"cover staff {cover_staff_id} is themselves absent (absence {clash[0]})"
            " during that window"
        )


def request_absence(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    starts_on: object,
    ends_on: object,
    kind: str = "annual",
    cover_staff_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", ABSENCE_KINDS)
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends < starts:
        raise ValidationError("ends_on must not be before starts_on")
    if (ends - starts).days + 1 > 366:
        raise ValidationError("an absence may span at most 366 days")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        staff = helpers.get_row(conn, "staff", staff_id)
        if not staff["active"]:
            raise RuleError(f"staff {staff_id} is inactive")
        overlap = helpers.first_row(
            conn,
            "SELECT id FROM staff_absences WHERE staff_id = ?"
            " AND status IN ('requested', 'approved')"
            " AND starts_on <= ? AND ends_on >= ?",
            (staff_id, ends.isoformat(), starts.isoformat()),
        )
        if overlap is not None:
            raise ConflictError(
                f"staff {staff_id} already has absence {overlap[0]} overlapping that window"
            )
        if cover_staff_id is not None:
            _check_cover(
                conn, staff_id=staff_id, cover_staff_id=cover_staff_id, starts=starts, ends=ends
            )
        absence_id = helpers.insert_audited(
            conn,
            actor,
            "staff_absences",
            "absence.request",
            staff_id=staff_id,
            kind=kind,
            starts_on=starts.isoformat(),
            ends_on=ends.isoformat(),
            cover_staff_id=cover_staff_id,
            note=note,
            audit_detail=f"staff={staff_id} {starts.isoformat()}..{ends.isoformat()}",
        )
        return absence_detail(conn, absence_id)


def decide_absence(
    store: Store,
    actor: str,
    absence_id: int,
    *,
    decision: str,
    approver_staff_id: int,
    on: object = None,
    cover_staff_id: int | None = None,
    cover_required_days: int | None = None,
    decision_note: str = "",
) -> entries.Record:
    """Approve or decline; approver is a supervisor/coordinator, never self.

    Approval requires the clinic's own ``cover_required_days``: an
    absence longer than that many days needs named cover when the
    absent colleague leads open matters or has deadlines in the
    window. The program invents no threshold; declining needs none.
    """
    actor, decision, day, decision_note = helpers.transition_inputs(
        actor, decision, ("approved", "declined"), on, decision_note, "decision/on/decision_note"
    )
    validation.require_not_future(day, "on")
    if decision == "declined" and not decision_note:
        raise ValidationError("decision_note is required when declining an absence")
    with store.write() as conn:
        absence = helpers.fetch_status(
            conn, "staff_absences", absence_id, "requested", "absence", "; cannot decide"
        )
        approver = helpers.get_row(conn, "staff", approver_staff_id)
        if approver["role"] not in APPROVER_ROLES:
            raise RuleError("absence approver must be a supervisor or coordinator")
        if approver_staff_id == int(absence["staff_id"]):
            raise RuleError("staff cannot approve their own absence")
        starts = date.fromisoformat(str(absence["starts_on"]))
        ends = date.fromisoformat(str(absence["ends_on"]))
        cover_id = cover_staff_id if cover_staff_id is not None else absence["cover_staff_id"]
        threshold = (
            validation.require_int(
                cover_required_days, "cover_required_days", minimum=0, maximum=366
            )
            if cover_required_days is not None
            else None
        )
        if decision == "approved":
            if threshold is None:
                raise ValidationError(
                    "cover_required_days is required when approving an absence:"
                    " state the clinic's own cover threshold in days"
                )
            impact = _impact(conn, int(absence["staff_id"]), starts, ends)
            needs_cover = (ends - starts).days + 1 > threshold and (
                impact["open_matters_led"] or impact["deadlines_in_window"]
            )
            if needs_cover and cover_id is None:
                raise RuleError(
                    f"absence over {threshold} days with open matters or deadlines"
                    " in the window needs named cover before approval"
                )
            if cover_id is not None:
                _check_cover(
                    conn,
                    staff_id=int(absence["staff_id"]),
                    cover_staff_id=int(cover_id),
                    starts=starts,
                    ends=ends,
                    exclude_absence_id=absence_id,
                )
        helpers.update_audited(
            conn,
            actor,
            "staff_absences",
            absence_id,
            "absence.decide",
            status=decision,
            cover_staff_id=cover_id,
            approver_staff_id=approver_staff_id,
            decided_on=day.isoformat(),
            decision_note=decision_note,
            audit_detail=(
                f"{decision} cover_required_days={threshold}"
                if decision == "approved"
                else decision
            ),
        )
        return absence_detail(conn, absence_id, as_of=day)


def transition_absence(
    store: Store, actor: str, absence_id: int, *, to_status: str, on: object = None
) -> entries.Record:
    """Cancel a requested/approved absence, or complete an elapsed one."""
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("cancelled", "completed"), on, "status/on"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        absence = helpers.get_row(conn, "staff_absences", absence_id)
        if to_status == "cancelled" and absence["status"] not in ("requested", "approved"):
            raise StateError(f"absence {absence_id} is {absence['status']}; cannot cancel")
        if to_status == "completed":
            if absence["status"] != "approved":
                raise StateError(f"absence {absence_id} is {absence['status']}; cannot complete")
            if day <= date.fromisoformat(str(absence["ends_on"])):
                raise RuleError("absence cannot complete before its end date has passed")
            open_items = helpers.row_count(
                conn,
                "absence_handover_items WHERE absence_id = ? AND status = 'open'",
                (absence_id,),
            )
            if open_items:
                raise RuleError(
                    f"absence has {open_items} open handover item(s); resolve them first"
                )
        helpers.update_audited(
            conn,
            actor,
            "staff_absences",
            absence_id,
            "absence.transition",
            status=to_status,
            audit_detail=to_status,
        )
        return absence_detail(conn, absence_id, as_of=day)


list_absences = listing.detail_lister(
    "staff_absences|starts_on, id|staff_id:int? status:str? as_of:object",
    absence_detail,
    ("day;parent:staff_id:staff;choice:status", ABSENCE_STATUSES),
)


def add_handover_item(
    store: Store,
    actor: str,
    *,
    absence_id: int,
    title: str,
    matter_id: int | None = None,
    due_on: object = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        absence = helpers.get_row(conn, "staff_absences", absence_id)
        if absence["status"] not in ("requested", "approved"):
            raise StateError(
                f"absence {absence_id} is {absence['status']}; cannot add handover items"
            )
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if matter["status"] == "closed":
                raise RuleError(f"matter {matter_id} is closed")
        return helpers.insert_row(
            conn,
            actor,
            "absence_handover_items",
            "absence.handover_add",
            absence_id=absence_id,
            matter_id=matter_id,
            title=title,
            due_on=entries.iso_or_none(due),
            audit_detail=f"absence={absence_id}",
        )


def resolve_handover_item(
    store: Store, actor: str, item_id: int, *, to_status: str, evidence: str = "", on: object = None
) -> entries.Record:
    actor, to_status, evidence = helpers.actor_choice_note(
        actor, to_status, "status", ("done", "waived"), evidence, note_field="evidence"
    )
    validation.require_present(
        evidence, "evidence is required: record what was handed over or why waived"
    )
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        helpers.fetch_status(conn, "absence_handover_items", item_id, "open", "handover item")
        return helpers.update_row(
            conn,
            actor,
            "absence_handover_items",
            item_id,
            "absence.handover_resolve",
            status=to_status,
            evidence=evidence,
            completed_on=day.isoformat(),
            audit_detail=to_status,
        )


def _absence_report_body(store: Store, day: date) -> entries.Record:
    horizon = day + timedelta(days=30)
    approved = list_absences(store, status="approved", as_of=day)
    requested = list_absences(store, status="requested", as_of=day)
    current = helpers.matching(approved, "phase", "current")
    upcoming = [
        a
        for a in approved
        if a["phase"] == "upcoming" and date.fromisoformat(str(a["starts_on"])) <= horizon
    ]
    elapsed = helpers.matching(approved, "phase", "elapsed")
    uncovered = [a for a in current + upcoming if not a["cover_staff_id"]]
    overdue_handover = helpers.query_dicts(
        store.conn,
        "SELECT h.* FROM absence_handover_items h"
        " JOIN staff_absences a ON a.id = h.absence_id"
        " WHERE h.status = 'open' AND h.due_on IS NOT NULL AND h.due_on < ?"
        " AND a.status IN ('requested', 'approved') ORDER BY h.due_on, h.id",
        (day.isoformat(),),
    )
    days_by_kind: entries.Counts = {}
    for absence in approved:
        days_by_kind[str(absence["kind"])] = days_by_kind.get(str(absence["kind"]), 0) + int(
            absence["days"]
        )
    cover_load: entries.Counts = {}
    for absence in current + upcoming:
        if absence["cover_staff_id"]:
            key = str(absence["cover_staff_id"])
            cover_load[key] = cover_load.get(key, 0) + 1
    return helpers.report_dict(
        day,
        totals=entries.lengths(
            requested=requested,
            currently_absent=current,
            upcoming_30d=upcoming,
            elapsed_uncompleted=elapsed,
            uncovered=uncovered,
            overdue_handover_items=overdue_handover,
        ),
        pending_requests=requested,
        currently_absent=current,
        upcoming=upcoming,
        elapsed_uncompleted=elapsed,
        uncovered=uncovered,
        overdue_handover_items=overdue_handover,
        approved_days_by_kind=days_by_kind,
        cover_load=cover_load,
    )


absence_report = listing.report_maker(_absence_report_body)
