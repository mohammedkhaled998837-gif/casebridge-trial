"""Grant milestone tracking: funder deliverables with verification.

Operations only. A milestone is an administrative commitment to a
funder (a report, a deliverable, a payment condition, a review).
Submission requires evidence; verification must come from someone
other than the submitter; a milestone cannot be submitted while its
dependency is unverified. Weighted completion per grant gives the
coordinator one honest progress number instead of a count of easy
tasks. Money itself stays in the funding module.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("deliverable", "report", "payment_condition", "review", "other")
STATUSES = ("pending", "in_progress", "submitted", "verified", "missed", "waived")
OPEN_STATUSES = ("pending", "in_progress", "submitted")
DONE_STATUSES = ("verified", "waived")


def _status_as_of(milestone: entries.Record, day: date) -> str:
    """The status the milestone had on ``day``, from its dated steps.

    A submission or verification dated after the day had not
    happened yet on that day, so an earlier report must not count
    it: a milestone verified in April was only submitted (or still
    pending) in March. Steps with no recorded day (waive, missed,
    start) keep their current status; their day is not invented.
    """
    status = str(milestone["status"])
    if status == "verified" and milestone["verified_on"]:
        if str(milestone["verified_on"]) > day.isoformat():
            status = "submitted"
    if status == "submitted" and milestone["submitted_on"]:
        if str(milestone["submitted_on"]) > day.isoformat():
            status = "pending"
    return status


def _milestone_flags(
    conn: entries.Conn, milestone: entries.Record, day: date, milestone_id: int
) -> None:
    milestone["status"] = _status_as_of(milestone, day)
    if milestone["submitted_on"] and str(milestone["submitted_on"]) > day.isoformat():
        milestone["submitted_on"] = None
        milestone["submitted_by_staff_id"] = None
        milestone["evidence_ref"] = None
    if milestone["verified_on"] and str(milestone["verified_on"]) > day.isoformat():
        milestone["verified_on"] = None
        milestone["verified_by_staff_id"] = None
    milestone["overdue"] = bool(
        milestone["status"] in OPEN_STATUSES
        and milestone["due_on"]
        and str(milestone["due_on"]) < day.isoformat()
    )
    blocked_by = None
    if milestone["depends_on_id"]:
        dependency = helpers.row_dict(
            helpers.get_row(conn, "grant_milestones", int(milestone["depends_on_id"]))
        )
        if _status_as_of(dependency, day) not in DONE_STATUSES:
            blocked_by = int(dependency["id"])
    milestone["blocked_by"] = blocked_by


milestone_detail = listing.detail_maker(
    "grant_milestones", _milestone_flags, id_name="milestone_id"
)


def add_milestone(
    store: Store,
    actor: str,
    *,
    grant_id: int,
    title: str,
    kind: str = "deliverable",
    due_on: object = None,
    owner_staff_id: int | None = None,
    weight: int = 1,
    depends_on_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    kind = validation.require_choice(kind, "kind", KINDS)
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    weight, note = helpers.int_note(weight, "weight", 1, 100, note, "note")
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] in ("closed", "rejected"):
            raise RuleError(f"grant {grant_id} is {grant['status']}; cannot add milestones")
        if due and grant["ends_on"] and due.isoformat() > str(grant["ends_on"]):
            raise ValidationError("due_on cannot be after the grant ends_on")
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            if not owner["active"]:
                raise RuleError(f"staff {owner_staff_id} is inactive")
        if depends_on_id is not None:
            dependency = helpers.get_row(conn, "grant_milestones", depends_on_id)
            if int(dependency["grant_id"]) != grant_id:
                raise RuleError("a milestone can only depend on a milestone of the same grant")
        milestone_id = int(
            helpers.insert_row(
                conn,
                actor,
                "grant_milestones",
                "milestone.add",
                grant_id=grant_id,
                title=title,
                kind=kind,
                due_on=entries.iso_or_none(due),
                owner_staff_id=owner_staff_id,
                weight=weight,
                depends_on_id=depends_on_id,
                note=note,
                audit_detail=title,
            )["id"]
        )
        return milestone_detail(conn, milestone_id)


def start_milestone(store: Store, actor: str, milestone_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        milestone = helpers.get_row(conn, "grant_milestones", milestone_id)
        if milestone["status"] not in ("pending", "missed"):
            raise StateError(f"milestone {milestone_id} is {milestone['status']}")
        conn.execute(
            "UPDATE grant_milestones SET status = 'in_progress', updated_at = ? WHERE id = ?",
            (helpers.now_iso(), milestone_id),
        )
        return audited(
            conn, actor, "milestone.start", "grant_milestones", milestone_id, milestone_detail
        )


def submit_milestone(
    store: Store,
    actor: str,
    milestone_id: int,
    *,
    evidence_ref: str,
    submitted_by_staff_id: int | None = None,
    on: object = None,
) -> entries.Record:
    actor, evidence_ref = helpers.actor_text(actor, evidence_ref, "evidence_ref", 500)
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        milestone = helpers.get_row(conn, "grant_milestones", milestone_id)
        if milestone["status"] not in ("pending", "in_progress", "missed"):
            raise StateError(f"milestone {milestone_id} is {milestone['status']}")
        detail = milestone_detail(conn, milestone_id, as_of=day)
        if detail["blocked_by"] is not None:
            raise RuleError(
                f"milestone {milestone_id} is blocked by unverified milestone"
                f" {detail['blocked_by']}"
            )
        helpers.check_ref(conn, "staff", submitted_by_staff_id)
        conn.execute(
            "UPDATE grant_milestones SET status = 'submitted', evidence_ref = ?,"
            " submitted_by_staff_id = ?, submitted_on = ?, updated_at = ? WHERE id = ?",
            (evidence_ref, submitted_by_staff_id, day.isoformat(), helpers.now_iso(), milestone_id),
        )
        helpers.audit(
            conn, actor, "milestone.submit", "grant_milestones", milestone_id, evidence_ref
        )
        return milestone_detail(conn, milestone_id, as_of=day)


def verify_milestone(
    store: Store, actor: str, milestone_id: int, *, verified_by_staff_id: int, on: object = None
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        milestone = helpers.get_row(conn, "grant_milestones", milestone_id)
        if milestone["status"] != "submitted":
            raise StateError(
                f"milestone {milestone_id} is {milestone['status']}; only submitted"
                " milestones can be verified"
            )
        helpers.require_order(
            day,
            milestone["submitted_on"],
            "on cannot be before it was submitted; a milestone is "
            "verified after its evidence arrives, not before",
        )
        verifier = helpers.get_row(conn, "staff", verified_by_staff_id)
        if not verifier["active"]:
            raise RuleError(f"staff {verified_by_staff_id} is inactive")
        if milestone["submitted_by_staff_id"] == verified_by_staff_id:
            raise RuleError("the submitter cannot verify their own milestone")
        conn.execute(
            "UPDATE grant_milestones SET status = 'verified', verified_by_staff_id = ?,"
            " verified_on = ?, updated_at = ? WHERE id = ?",
            (verified_by_staff_id, day.isoformat(), helpers.now_iso(), milestone_id),
        )
        helpers.audit(conn, actor, "milestone.verify", "grant_milestones", milestone_id)
        return milestone_detail(conn, milestone_id, as_of=day)


def waive_milestone(store: Store, actor: str, milestone_id: int, *, reason: str) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 500)
    with store.write() as conn:
        milestone = helpers.get_row(conn, "grant_milestones", milestone_id)
        if milestone["status"] in DONE_STATUSES:
            raise StateError(f"milestone {milestone_id} is already {milestone['status']}")
        conn.execute(
            "UPDATE grant_milestones SET status = 'waived', waive_reason = ?,"
            " updated_at = ? WHERE id = ?",
            (reason, helpers.now_iso(), milestone_id),
        )
        return audited(
            conn,
            actor,
            "milestone.waive",
            "grant_milestones",
            milestone_id,
            milestone_detail,
            reason,
        )


def mark_missed(
    store: Store, actor: str, milestone_id: int, *, as_of: object = None
) -> entries.Record:
    actor, day = helpers.actor_day(actor, as_of, "as_of")
    with store.write() as conn:
        milestone = helpers.get_row(conn, "grant_milestones", milestone_id)
        if milestone["status"] not in ("pending", "in_progress"):
            raise StateError(f"milestone {milestone_id} is {milestone['status']}")
        if not milestone["due_on"] or str(milestone["due_on"]) >= day.isoformat():
            raise RuleError(f"milestone {milestone_id} is not past its due date")
        conn.execute(
            "UPDATE grant_milestones SET status = 'missed', updated_at = ? WHERE id = ?",
            (helpers.now_iso(), milestone_id),
        )
        helpers.audit(conn, actor, "milestone.missed", "grant_milestones", milestone_id)
        return milestone_detail(conn, milestone_id, as_of=day)


list_milestones = listing.detail_lister(
    "grant_milestones|due_on IS NULL, due_on, id|grant_id:int? status:str? as_of:object",
    milestone_detail,
    ("day;parent:grant_id:grants;choice:status", STATUSES),
)


def grant_progress(store: Store, grant_id: int, *, as_of: object = None) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    grant = helpers.row_dict(helpers.get_row(store.conn, "grants", grant_id))
    milestones = list_milestones(store, grant_id=grant_id, as_of=day)
    total_weight = sum(int(m["weight"]) for m in milestones)
    done_weight = sum(int(m["weight"]) for m in milestones if m["status"] in DONE_STATUSES)
    return {
        "grant_id": grant_id,
        "funder": grant["funder"],
        "grant_status": grant["status"],
        "milestones": milestones,
        "total_weight": total_weight,
        "done_weight": done_weight,
        "completion_pct": entries.percent(done_weight, total_weight, digits=1),
        "overdue": [m for m in milestones if m["overdue"]],
        "blocked": [m for m in milestones if m["blocked_by"] is not None],
        "awaiting_verification": [m for m in milestones if m["status"] == "submitted"],
    }


def _milestones_report_body(store: Store, day: date) -> entries.Record:
    milestones = list_milestones(store, as_of=day)
    horizon = (day + timedelta(days=30)).isoformat()
    upcoming = [
        m
        for m in milestones
        if m["status"] in OPEN_STATUSES
        and m["due_on"]
        and day.isoformat() <= str(m["due_on"]) <= horizon
    ]
    grant_ids = sorted({int(m["grant_id"]) for m in milestones})
    return {
        "as_of": day.isoformat(),
        "totals": {
            "milestones": len(milestones),
            "open": sum(1 for m in milestones if m["status"] in OPEN_STATUSES),
            **helpers.field_totals(milestones, "status", "verified waived missed"),
            "overdue": sum(1 for m in milestones if m["overdue"]),
            "blocked": sum(1 for m in milestones if m["blocked_by"] is not None),
            "awaiting_verification": sum(1 for m in milestones if m["status"] == "submitted"),
            "due_within_30d": len(upcoming),
        },
        "overdue": [m for m in milestones if m["overdue"]],
        "due_within_30d": upcoming,
        "grants": [
            {
                "grant_id": gid,
                "completion_pct": grant_progress(store, gid, as_of=day)["completion_pct"],
            }
            for gid in grant_ids
        ],
    }


milestones_report = listing.report_maker(_milestones_report_body)
