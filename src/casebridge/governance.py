"""Board and governance: members, meetings, decisions register.

Tracks who governs the clinic, when they met, whether the meeting
was quorate, who declared a conflict of interest, and what was
decided with an owner and due date for implementation. A decision
can only be recorded as approved at a held, quorate meeting, and
overdue implementation surfaces in reporting rather than being
forgotten in minutes. Administrative record-keeping only.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError, ValidationError
from .store import Store

MINUTES_STATUSES = ("pending", "drafted", "approved")


def add_board_member(
    store: Store,
    actor: str,
    *,
    full_name: str,
    appointed_on: object,
    role: str = "trustee",
    term_ends_on: object = None,
    contact: str = "",
    note: str = "",
) -> entries.Record:
    actor, full_name = helpers.actor_text(actor, full_name, "full_name", 200)
    role = validation.require_choice(role, "role", validation.BOARD_ROLES)
    appointed = validation.parse_date(appointed_on, "appointed_on")
    term_ends = (
        validation.parse_date(term_ends_on, "term_ends_on") if term_ends_on is not None else None
    )
    if term_ends is not None and term_ends <= appointed:
        raise ValidationError("term_ends_on must be after appointed_on")
    with store.write() as conn:
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM board_members WHERE normalized_name = ? AND active = 1",
            (validation.normalize_name(full_name),),
        )
        if duplicate:
            raise RuleError(f"active board member '{full_name}' already exists")
        if role in ("chair", "treasurer", "secretary"):
            holder = helpers.first_row(
                conn,
                "SELECT id, full_name FROM board_members WHERE role = ? AND active = 1",
                (role,),
            )
            if holder:
                raise RuleError(
                    f"role {role} is already held by {holder['full_name']} (id {holder['id']})"
                )
        return helpers.insert_row(
            conn,
            actor,
            "board_members",
            "governance.member_add",
            full_name=full_name,
            normalized_name=validation.normalize_name(full_name),
            role=role,
            appointed_on=appointed.isoformat(),
            term_ends_on=entries.iso_or_none(term_ends),
            contact=validation.optional_text(contact, "contact", max_len=200),
            note=validation.optional_text(note, "note"),
            audit_detail=role,
        )


def retire_board_member(store: Store, actor: str, member_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        member = helpers.get_row(conn, "board_members", member_id)
        if not member["active"]:
            raise StateError(f"board member {member_id} is already retired")
        helpers.update_fields(conn, "board_members", member_id, active=0)
        return audit_row(conn, actor, "governance.member_retire", "board_members", member_id)


def list_board_members(
    store: Store, *, include_inactive: bool = False, as_of: object = None
) -> list[entries.Record]:
    members = listing.row_list(
        store,
        "board_members|role, full_name",
        "*",
        (("day", as_of), ("unless", "active = 1", include_inactive)),
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    for member in members:
        term_ends = member["term_ends_on"]
        member["term_expired"] = bool(term_ends and term_ends < day.isoformat())
        member["term_ends_within_90d"] = bool(
            term_ends and day.isoformat() <= term_ends <= (day + timedelta(days=90)).isoformat()
        )
    return members


def schedule_meeting(
    store: Store,
    actor: str,
    *,
    title: str,
    starts_at: object,
    ends_at: object,
    kind: str = "board",
    location: str = "",
    quorum_required: int = 1,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    kind = validation.require_choice(kind, "kind", validation.MEETING_KINDS)
    quorum_required = validation.require_int(
        quorum_required, "quorum_required", minimum=1, maximum=100
    )
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    with store.write() as conn:
        active_members = helpers.row_count(conn, "board_members WHERE active = 1")
        if quorum_required > active_members:
            raise RuleError(
                f"quorum {quorum_required} exceeds {active_members} active board member(s)"
            )
        overlap = helpers.overlapping_rows(
            conn.execute(
                "SELECT id, starts_at, ends_at FROM governance_meetings WHERE status = 'scheduled'"
            ).fetchall(),
            starts,
            ends,
        )
        if overlap:
            raise RuleError(f"governance meeting {overlap[0]['id']} overlaps this time")
        meeting_id = helpers.insert_audited(
            conn,
            actor,
            "governance_meetings",
            "governance.meeting_schedule",
            title=title,
            kind=kind,
            starts_at=starts.isoformat(),
            ends_at=ends.isoformat(),
            location=validation.optional_text(location, "location", max_len=300),
            quorum_required=quorum_required,
            audit_detail=title,
        )
        return get_meeting(store, meeting_id)


def get_meeting(store: Store, meeting_id: int) -> entries.Record:
    conn = store.conn
    meeting = helpers.row_dict(helpers.get_row(conn, "governance_meetings", meeting_id))
    meeting["attendance"] = helpers.query_dicts(
        conn,
        "SELECT a.*, b.full_name, b.role FROM meeting_attendance a"
        " JOIN board_members b ON b.id = a.board_member_id"
        " WHERE a.meeting_id = ? ORDER BY b.full_name",
        (meeting_id,),
    )
    present = sum(1 for a in meeting["attendance"] if a["attendance"] == "present")
    meeting["present_count"] = present
    meeting["quorate"] = present >= helpers.row_int(meeting, "quorum_required")
    meeting["decisions"] = helpers.child_rows(
        conn, "governance_decisions|meeting_id|id", meeting_id
    )
    return meeting


def record_attendance(
    store: Store,
    actor: str,
    meeting_id: int,
    *,
    board_member_id: int,
    attendance: str = "present",
    conflict_declared: bool = False,
    conflict_note: str = "",
) -> entries.Record:
    actor, attendance = helpers.actor_choice(
        actor, attendance, "attendance", validation.ATTENDANCE_KINDS
    )
    if conflict_declared and not str(conflict_note).strip():
        raise ValidationError("conflict_note is required when a conflict is declared")
    with store.write() as conn:
        meeting = helpers.get_row(conn, "governance_meetings", meeting_id)
        if meeting["status"] == "cancelled":
            raise StateError(f"meeting {meeting_id} is cancelled")
        member = helpers.get_row(conn, "board_members", board_member_id)
        if not member["active"]:
            raise RuleError(f"board member {board_member_id} is retired")
        conn.execute(
            "INSERT INTO meeting_attendance (meeting_id, board_member_id, attendance,"
            " conflict_declared, conflict_note, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (meeting_id, board_member_id) DO UPDATE SET"
            " attendance = excluded.attendance,"
            " conflict_declared = excluded.conflict_declared,"
            " conflict_note = excluded.conflict_note, updated_at = excluded.updated_at",
            (
                meeting_id,
                board_member_id,
                attendance,
                int(bool(conflict_declared)),
                validation.optional_text(conflict_note, "conflict_note"),
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        helpers.audit(
            conn,
            actor,
            "governance.attendance",
            "governance_meetings",
            meeting_id,
            f"member={board_member_id} {attendance}",
        )
        return get_meeting(store, meeting_id)


def transition_meeting(
    store: Store,
    actor: str,
    meeting_id: int,
    *,
    to_status: str,
    minutes_status: entries.OptText = None,
    reason: str = "",
) -> entries.Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", validation.MEETING_STATUSES
    )
    if minutes_status is not None:
        minutes_status = validation.require_choice(
            minutes_status, "minutes_status", MINUTES_STATUSES
        )
    with store.write() as conn:
        meeting = helpers.get_row(conn, "governance_meetings", meeting_id)
        allowed = {"scheduled": {"held", "cancelled"}, "held": {"held"}, "cancelled": set()}
        if to_status not in allowed[meeting["status"]]:
            raise StateError(f"meeting {meeting_id} cannot move {meeting['status']} -> {to_status}")
        if to_status == "cancelled":
            reason = validation.require_text(reason, "reason")
            helpers.update_fields(
                conn, "governance_meetings", meeting_id, status="cancelled", cancel_reason=reason
            )
        else:
            present = helpers.row_count(
                conn,
                "meeting_attendance WHERE meeting_id = ? AND attendance = 'present'",
                (meeting_id,),
            )
            if present < meeting["quorum_required"]:
                raise RuleError(
                    f"meeting is not quorate: {present} present,"
                    f" quorum is {meeting['quorum_required']}"
                )
            conn.execute(
                "UPDATE governance_meetings SET status = 'held',"
                " minutes_status = COALESCE(?, minutes_status), updated_at = ? WHERE id = ?",
                (minutes_status, helpers.now_iso(), meeting_id),
            )
        helpers.audit(
            conn,
            actor,
            "governance.meeting_transition",
            "governance_meetings",
            meeting_id,
            to_status,
        )
        return get_meeting(store, meeting_id)


def schedule_series(
    store: Store,
    actor: str,
    *,
    title_prefix: str,
    first_starts_at: object,
    duration_minutes: int,
    occurrences: int,
    interval_months: int = 3,
    kind: str = "board",
    location: str = "",
    quorum_required: int = 1,
) -> entries.Record:
    """Schedule a recurring governance calendar (e.g. quarterly board).

    Each occurrence is created through the normal meeting rules;
    occurrences that clash with an existing meeting are skipped and
    reported rather than aborting the whole series.
    """
    actor, title_prefix = helpers.actor_text(actor, title_prefix, "title_prefix", 200)
    duration_minutes = validation.require_int(
        duration_minutes, "duration_minutes", minimum=15, maximum=720
    )
    occurrences = validation.require_int(occurrences, "occurrences", minimum=1, maximum=24)
    interval_months = validation.require_int(
        interval_months, "interval_months", minimum=1, maximum=12
    )
    first = validation.parse_datetime(first_starts_at, "first_starts_at")
    created: list[int] = []
    skipped: list[entries.Record] = []
    for index in range(occurrences):
        month_index = first.month - 1 + index * interval_months
        year = first.year + month_index // 12
        month = month_index % 12 + 1
        # Clamp day for short months (e.g. 31 Jan -> 28 Feb).
        day = min(
            first.day,
            [
                31,
                29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                31,
                30,
                31,
                30,
                31,
                31,
                30,
                31,
                30,
                31,
            ][month - 1],
        )
        starts = first.replace(year=year, month=month, day=day)
        ends = starts + timedelta(minutes=duration_minutes)
        try:
            meeting = schedule_meeting(
                store,
                actor,
                title=f"{title_prefix} {starts.date().isoformat()}",
                starts_at=starts.isoformat(),
                ends_at=ends.isoformat(),
                kind=kind,
                location=location,
                quorum_required=quorum_required,
            )
        except RuleError as exc:
            skipped.append({"starts_at": starts.isoformat(), "reason": exc.message})
        else:
            created.append(helpers.row_int(meeting, "id"))
    return {"created_meeting_ids": created, "created": len(created), "skipped": skipped}


def list_meetings(
    store: Store, *, status: entries.OptText = None, kind: entries.OptText = None
) -> list[entries.Record]:
    meetings = listing.row_list(
        store,
        "governance_meetings m|m.starts_at",
        "m.*, (SELECT COUNT(*) FROM meeting_attendance a "
        "WHERE a.meeting_id = m.id AND a.attendance = 'present') AS present_count, "
        "(SELECT COUNT(*) FROM governance_decisions d WHERE d.meeting_id = m.id) "
        "AS decision_count",
        (
            ("choice", "status", status, validation.MEETING_STATUSES),
            ("choice", "kind", kind, validation.MEETING_KINDS),
        ),
    )
    for meeting in meetings:
        meeting["quorate"] = helpers.row_int(meeting, "present_count") >= helpers.row_int(
            meeting, "quorum_required"
        )
    return meetings


def update_board_member(
    store: Store,
    actor: str,
    member_id: int,
    *,
    term_ends_on: object = None,
    contact: entries.OptText = None,
    note: entries.OptText = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    updates: entries.Record = {}
    if term_ends_on is not None:
        updates["term_ends_on"] = validation.parse_date(term_ends_on, "term_ends_on").isoformat()
    if contact is not None:
        updates["contact"] = validation.optional_text(contact, "contact", max_len=200)
    if note is not None:
        updates["note"] = validation.optional_text(note, "note")
    if not updates:
        raise ValidationError("nothing to update")
    with store.write() as conn:
        member = helpers.get_row(conn, "board_members", member_id)
        if "term_ends_on" in updates and updates["term_ends_on"] <= member["appointed_on"]:
            raise ValidationError("term_ends_on must be after appointed_on")
        assignments = ", ".join(f"{column} = ?" for column in updates)
        conn.execute(
            f"UPDATE board_members SET {assignments}, updated_at = ? WHERE id = ?",
            (*updates.values(), helpers.now_iso(), member_id),
        )
        return audit_row(
            conn,
            actor,
            "governance.member_update",
            "board_members",
            member_id,
            ",".join(sorted(updates)),
        )


# Decisions register lives in governance_decisions; re-exported here
# so callers keep one import surface. Imported last to avoid a cycle.

from .governance_decisions import (  # noqa: E402, I001
    defer_decision as defer_decision,
    governance_report as governance_report,
    implement_decision as implement_decision,
    list_decisions as list_decisions,
    record_decision as record_decision,
)
