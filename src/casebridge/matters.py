"""Matters, document checklists and deadlines."""

from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .declared import tuple_map
from .errors import RuleError, StateError
from .listing_declared import ListFilter
from .store import Store

# Starting checklists per issue area. These are administrative prompts
# for staff to adapt, not advice about what any case legally requires.
CHECKLISTS = tuple_map(
    """
housing: Photo identification | Lease or occupancy agreement | Rent payment records | Notices
  received
immigration: Photo identification | Passport or travel document | Prior application receipts |
  Proof of address
family: Photo identification | Household composition record | Existing court orders | Income records
benefits: Photo identification | Benefit award letters | Income records | Agency correspondence
employment: Photo identification | Pay records | Employment contract or offer letter | Workplace
  correspondence
consumer: Photo identification | Contract or receipts | Billing statements | Correspondence with
  the business
other: Photo identification | Supporting records
    """
)

MATTER_OPEN_STATUSES = ("open", "on_hold")


def _check_lead(conn: entries.Conn, staff_id: int) -> entries.Row:
    staff = helpers.get_row(conn, "staff", staff_id)
    if not staff["active"]:
        raise RuleError(f"staff {staff_id} is inactive")
    if staff["role"] not in ("attorney", "paralegal", "supervisor"):
        raise RuleError(f"staff {staff_id} ({staff['role']}) cannot lead a matter")
    open_count = conn.execute(
        "SELECT COUNT(*) FROM matters WHERE lead_staff_id = ? AND status != 'closed'", (staff_id,)
    ).fetchone()[0]
    if open_count >= staff["capacity"]:
        raise RuleError(
            f"staff {staff_id} is at capacity ({open_count}/{staff['capacity']} open matters)"
        )
    return staff


def create_matter_for_intake(
    conn: entries.Conn,
    actor: str,
    intake: entries.Row,
    *,
    title: str,
    opened_on: date,
    lead_staff_id: int | None,
) -> entries.Record:
    if lead_staff_id is not None:
        _check_lead(conn, lead_staff_id)
    cur = conn.execute(
        "INSERT INTO matters (intake_id, person_id, issue_area, title, status, priority,"
        " lead_staff_id, opened_on, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'open', ?, ?, ?, ?, ?)",
        (
            intake["id"],
            intake["person_id"],
            intake["issue_area"],
            title,
            intake["urgency"],
            lead_staff_id,
            opened_on.isoformat(),
            helpers.now_iso(),
            helpers.now_iso(),
        ),
    )
    matter_id = helpers.last_id(cur)
    for doc_name in CHECKLISTS[intake["issue_area"]]:
        conn.execute(
            "INSERT INTO documents (matter_id, name, required, status, created_at)"
            " VALUES (?, ?, 1, 'needed', ?)",
            (matter_id, doc_name, helpers.now_iso()),
        )
    return audited(conn, actor, "matter.open", "matters", matter_id, matter_detail, title)


def matter_detail(conn: entries.Conn, matter_id: int) -> entries.Record:
    matter = helpers.row_dict(helpers.get_row(conn, "matters", matter_id))
    matter["person_name"] = helpers.get_row(conn, "persons", matter["person_id"])["full_name"]
    matter["documents"] = helpers.select_rows(
        conn, "documents WHERE matter_id = ? ORDER BY id", (matter_id,)
    )
    matter["pending_deadlines"] = conn.execute(
        "SELECT COUNT(*) FROM deadlines WHERE matter_id = ? AND status = 'pending'", (matter_id,)
    ).fetchone()[0]
    return matter


def get_matter(store: Store, matter_id: int) -> entries.Record:
    return matter_detail(store.conn, matter_id)


MATTER_STATUSES = MATTER_OPEN_STATUSES + ("closed",)


def list_matters(
    store: Store, *, status: str | None = None, lead_staff_id: int | None = None
) -> list[entries.Record]:
    """Matters by status/lead; bogus filter values refused by name."""
    filters: list[ListFilter] = []
    if status is not None:
        validation.require_choice(status, "status", MATTER_STATUSES)
        filters.append(("eq", "status", status))
    if lead_staff_id is not None:
        helpers.get_row(store.conn, "staff", lead_staff_id)
        filters.append(("eq", "lead_staff_id", lead_staff_id))
    return listing.detail_list(store, "matters|opened_on, id", matter_detail, tuple(filters))


def assign_matter(
    store: Store, actor: str, matter_id: int, *, lead_staff_id: int
) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed; cannot reassign")
        if matter["lead_staff_id"] != lead_staff_id:
            _check_lead(conn, lead_staff_id)
        helpers.update_audited(
            conn,
            actor,
            "matters",
            matter_id,
            "matter.assign",
            lead_staff_id=lead_staff_id,
            audit_detail=f"lead={lead_staff_id}",
        )
        return matter_detail(conn, matter_id)


def set_matter_priority(
    store: Store, actor: str, matter_id: int, *, priority: str
) -> entries.Record:
    actor, priority = helpers.actor_choice(actor, priority, "priority", validation.URGENCIES)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed")
        helpers.update_audited(
            conn,
            actor,
            "matters",
            matter_id,
            "matter.priority",
            priority=priority,
            audit_detail=priority,
        )
        return matter_detail(conn, matter_id)


def hold_matter(store: Store, actor: str, matter_id: int, *, reason: str) -> entries.Record:
    return _transition_matter(store, actor, matter_id, "on_hold", reason)


def resume_matter(store: Store, actor: str, matter_id: int) -> entries.Record:
    return _transition_matter(store, actor, matter_id, "open", "")


def _transition_matter(
    store: Store, actor: str, matter_id: int, target: str, reason: str
) -> entries.Record:
    actor = helpers.require_actor(actor)
    if target == "on_hold":
        reason = validation.require_text(reason, "reason", max_len=1000)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        expected = "open" if target == "on_hold" else "on_hold"
        if matter["status"] != expected:
            raise StateError(f"matter {matter_id} is {matter['status']}; cannot move to {target}")
        helpers.update_audited(
            conn,
            actor,
            "matters",
            matter_id,
            f"matter.{target}",
            status=target,
            audit_detail=reason,
        )
        return matter_detail(conn, matter_id)


def close_matter(
    store: Store,
    actor: str,
    matter_id: int,
    *,
    closed_on: object,
    reason: str,
    force_reason: str = "",
    outcome_code: str = "",
) -> entries.Record:
    """Close only when deadlines and required documents are settled.

    Pending deadlines or unverified required documents block closure
    unless ``force_reason`` records why closing anyway is correct.
    """
    actor, closed = helpers.actor_date(actor, closed_on, "closed_on")
    reason = validation.require_text(reason, "reason", max_len=1000)
    force_reason = validation.optional_text(force_reason, "force_reason")
    if outcome_code:
        outcome_code = validation.require_choice(
            outcome_code, "outcome_code", validation.OUTCOME_CODES
        )
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is already closed")
        helpers.require_order(
            closed, matter["opened_on"], "closed_on cannot be before opened_on", error=RuleError
        )
        pending = conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE matter_id = ? AND status = 'pending'",
            (matter_id,),
        ).fetchone()[0]
        unverified = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE matter_id = ? AND required = 1"
            " AND status NOT IN ('verified', 'waived', 'not_applicable')",
            (matter_id,),
        ).fetchone()[0]
        if (pending or unverified) and not force_reason:
            raise RuleError(
                f"cannot close: {pending} pending deadline(s),"
                f" {unverified} unverified required document(s)"
                " (record a force_reason to close anyway)"
            )
        helpers.update_fields(
            conn,
            "matters",
            matter_id,
            status="closed",
            closed_on=closed.isoformat(),
            close_reason=reason,
            outcome_code=outcome_code,
            outcome_recorded_on=closed.isoformat() if outcome_code else None,
        )
        helpers.audit(
            conn,
            actor,
            "matter.close",
            "matters",
            matter_id,
            reason + (f" | forced: {force_reason}" if force_reason else ""),
        )
        return matter_detail(conn, matter_id)


def record_outcome(
    store: Store, actor: str, matter_id: int, *, outcome_code: str, recorded_on: object
) -> entries.Record:
    """Record or correct the administrative outcome of a closed matter."""
    actor, outcome_code = helpers.actor_choice(
        actor, outcome_code, "outcome_code", validation.OUTCOME_CODES
    )
    recorded = validation.parse_date(recorded_on, "recorded_on")
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] != "closed":
            raise StateError(f"matter {matter_id} is {matter['status']}; outcomes close matters")
        helpers.require_order(
            recorded, matter["closed_on"], "recorded_on cannot be before closed_on", error=RuleError
        )
        helpers.update_audited(
            conn,
            actor,
            "matters",
            matter_id,
            "matter.outcome",
            outcome_code=outcome_code,
            outcome_recorded_on=recorded.isoformat(),
            audit_detail=outcome_code,
        )
        return matter_detail(conn, matter_id)


from .matters_records import (  # noqa: E402
    add_deadline as add_deadline,
    add_document as add_document,
    correct_document as correct_document,
    list_deadlines as list_deadlines,
    list_documents as list_documents,
    receive_document as receive_document,
    resolve_deadline as resolve_deadline,
    update_deadline as update_deadline,
    verify_document as verify_document,
    waive_document as waive_document,
)


def update_matter(
    store: Store,
    actor: str,
    matter_id: int,
    *,
    title: str = "",
    opened_on: object = None,
    lead_staff_id: int | None = None,
) -> entries.Record:
    """Correct title/opened date/lead; empty keeps current."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        new_title = (
            validation.require_text(title, "title") if str(title).strip() else matter["title"]
        )
        opened = matter["opened_on"]
        if opened_on:
            opened_date = validation.parse_date(opened_on, "opened_on")
            if matter["closed_on"] and opened_date.isoformat() > str(matter["closed_on"]):
                raise RuleError("opened_on cannot be after closed_on")
            opened = opened_date.isoformat()
        if lead_staff_id is not None and lead_staff_id != matter["lead_staff_id"]:
            if matter["status"] == "closed":
                raise StateError(f"matter {matter_id} is closed; reopen before reassign")
            _check_lead(conn, lead_staff_id)
        helpers.update_fields(
            conn,
            "matters",
            matter_id,
            title=new_title,
            opened_on=opened,
            lead_staff_id=lead_staff_id if lead_staff_id is not None else matter["lead_staff_id"],
        )
        helpers.audit(conn, actor, "matter.update", "matters", matter_id, new_title)
        return matter_detail(conn, matter_id)


def reopen_matter(store: Store, actor: str, matter_id: int, *, reason: str) -> entries.Record:
    """Undo a mistaken close; reason audited, nothing deleted.

    Recurring rules resume: an occurrence resolved while the matter
    was closed skipped its chain spawn, so reopening generates that
    one next occurrence (never a duplicate of a pending one).
    """
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] != "closed":
            raise StateError(f"matter {matter_id} is {matter['status']}; not closed")
        helpers.update_fields(
            conn,
            "matters",
            matter_id,
            status="open",
            closed_on=None,
            close_reason="",
            outcome_code="",
            outcome_recorded_on=None,
        )
        helpers.audit(conn, actor, "matter.reopen", "matters", matter_id, reason)
        from .recurrence import spawn_skipped_on_reopen

        spawn_skipped_on_reopen(conn, actor, matter_id)
        return matter_detail(conn, matter_id)
