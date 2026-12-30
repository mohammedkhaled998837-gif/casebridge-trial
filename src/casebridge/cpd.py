"""Staff continuing professional development: requirements and goals.

Operations only. A requirement is the clinic's own target (minutes of
verified development for a role over a period); Casebridge records
activities and who verified them, and never certifies competence.
Only activities linked to a requirement count towards it, so the same
hour cannot silently satisfy two requirements.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, ValidationError
from .store import Store

CPD_CATEGORIES = tuple(
    "professional_practice safeguarding ethics supervision technology wellbeing other".split()
)
REQUIREMENT_STATUSES = validation.ACTIVE_RETIRED
ACTIVITY_STATUSES = ("logged", "verified", "rejected")
GOAL_STATUSES = ("open", "achieved", "missed", "dropped")
VERIFIER_ROLES = validation.LEAD_ROLES


def requirement_detail(conn: Conn, requirement_id: int, *, as_of: date | None = None) -> Record:
    req = helpers.fetch_dict(conn, "cpd_requirements", requirement_id)
    day = as_of or date.today()
    staff_rows = conn.execute(
        "SELECT id, name FROM staff WHERE active = 1 AND role = ? ORDER BY id", (req["role"],)
    ).fetchall()
    progress: list[Record] = []
    for staff in staff_rows:
        # As of a day, an activity counts only once it had happened,
        # and as verified only once its decision day had arrived; a
        # decision dated later leaves it pending on the earlier day,
        # so April verification never rewrites March progress.
        verified = helpers.sum_rows(
            conn,
            "minutes",
            "cpd_activities WHERE requirement_id = ? AND staff_id = ?"
            " AND status = 'verified' AND occurred_on <= ?"
            " AND (decided_on IS NULL OR decided_on <= ?)",
            (requirement_id, int(staff["id"]), day.isoformat(), day.isoformat()),
        )
        pending = helpers.sum_rows(
            conn,
            "minutes",
            "cpd_activities WHERE requirement_id = ? AND staff_id = ?"
            " AND occurred_on <= ? AND (status = 'logged' OR decided_on > ?)",
            (requirement_id, int(staff["id"]), day.isoformat(), day.isoformat()),
        )
        required = int(req["required_minutes"])
        progress.append(
            {
                "staff_id": int(staff["id"]),
                "staff_name": str(staff["name"]),
                "verified_minutes": verified,
                "pending_minutes": pending,
                "remaining_minutes": max(0, required - verified),
                "pct": round(100.0 * verified / required, 1) if required else 100.0,
                "met": verified >= required,
            }
        )
    req["staff_progress"] = progress
    req["staff_met"] = sum(1 for p in progress if p["met"])
    req["staff_total"] = len(progress)
    req["period_over"] = date.fromisoformat(str(req["ends_on"])) < day
    req["days_remaining"] = (date.fromisoformat(str(req["ends_on"])) - day).days
    return req


def add_requirement(
    store: Store,
    actor: str,
    *,
    role: str,
    title: str,
    starts_on: object,
    ends_on: object,
    required_minutes: int,
    owner_staff_id: int | None = None,
    note: str = "",
) -> Record:
    actor, role = helpers.actor_choice(actor, role, "role", validation.STAFF_ROLES)
    title = validation.require_text(title, "title")
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    helpers.require_order(ends, starts, "ends_on must be after starts_on", strict=True)
    required_minutes = validation.require_int(
        required_minutes, "required_minutes", minimum=1, maximum=100_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        overlap = conn.execute(
            "SELECT id FROM cpd_requirements WHERE role = ? AND status = 'active'"
            " AND starts_on <= ? AND ends_on >= ?",
            (role, ends.isoformat(), starts.isoformat()),
        ).fetchone()
        if overlap is not None:
            raise RuleError(
                f"active CPD requirement {int(overlap[0])} already covers role {role}"
                " in that period"
            )
        requirement_id = helpers.insert_audited(
            conn,
            actor,
            "cpd_requirements",
            "cpd.requirement.add",
            role=role,
            title=title,
            starts_on=starts.isoformat(),
            ends_on=ends.isoformat(),
            required_minutes=required_minutes,
            owner_staff_id=owner_staff_id,
            note=note,
            audit_detail=role,
        )
        return requirement_detail(conn, requirement_id)


def retire_requirement(store: Store, actor: str, requirement_id: int, *, reason: str) -> Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        helpers.fetch_status(conn, "cpd_requirements", requirement_id, "active", "CPD requirement")
        helpers.update_fields(
            conn, "cpd_requirements", requirement_id, status="retired", retire_reason=reason
        )
        helpers.audit(
            conn, actor, "cpd.requirement.retire", "cpd_requirements", requirement_id, reason[:120]
        )
        return requirement_detail(conn, requirement_id)


list_requirements = listing.detail_lister(
    "cpd_requirements|ends_on, id|role:str? status:str? as_of:object",
    requirement_detail,
    ("day;choice:role;choice:status", validation.STAFF_ROLES, REQUIREMENT_STATUSES),
)


def activity_detail(conn: Conn, activity_id: int) -> Record:
    return helpers.fetch_dict(conn, "cpd_activities", activity_id)


def log_activity(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    title: str,
    occurred_on: object,
    minutes: int,
    category: str = "professional_practice",
    provider: str = "",
    evidence_ref: str = "",
    requirement_id: int | None = None,
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    occurred = validation.require_not_future(
        validation.parse_date(occurred_on, "occurred_on"), "occurred_on"
    )
    minutes = validation.require_int(minutes, "minutes", minimum=1, maximum=1440)
    category, provider = helpers.choice_note(
        category, "category", CPD_CATEGORIES, provider, note_field="provider", note_max_len=200
    )
    evidence_ref = validation.optional_text(evidence_ref, "evidence_ref", max_len=500)
    with store.write() as conn:
        staff = helpers.active_staff(conn, staff_id)
        if requirement_id is not None:
            req = helpers.fetch_status(
                conn, "cpd_requirements", requirement_id, "active", "CPD requirement"
            )
            if req["role"] != staff["role"]:
                raise RuleError(
                    f"requirement {requirement_id} is for role {req['role']}, not {staff['role']}"
                )
            if not (str(req["starts_on"]) <= occurred.isoformat() <= str(req["ends_on"])):
                raise RuleError("activity date falls outside the requirement period")
        duplicate = conn.execute(
            "SELECT id FROM cpd_activities WHERE staff_id = ? AND lower(title) = lower(?)"
            " AND occurred_on = ? AND minutes = ? AND status != 'rejected'",
            (staff_id, title, occurred.isoformat(), minutes),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(f"activity {int(duplicate[0])} already logs this session")
        activity_id = helpers.insert_audited(
            conn,
            actor,
            "cpd_activities",
            "cpd.activity.log",
            staff_id=staff_id,
            requirement_id=requirement_id,
            title=title,
            category=category,
            provider=provider,
            occurred_on=occurred.isoformat(),
            minutes=minutes,
            evidence_ref=evidence_ref,
            audit_detail=f"staff={staff_id}",
        )
        return activity_detail(conn, activity_id)


def decide_activity(
    store: Store,
    actor: str,
    activity_id: int,
    *,
    decision: str,
    verified_by_staff_id: int,
    on: object = None,
    note: str = "",
) -> Record:
    """Verify or reject a logged activity; never by the staff member."""
    actor, decision, day, note = helpers.transition_inputs(
        actor, decision, ("verified", "rejected"), on, note, "decision/on/note"
    )
    validation.require_not_future(day, "on")
    if decision == "rejected" and not note:
        raise ValidationError("rejecting a CPD activity needs a note")
    with store.write() as conn:
        activity = helpers.fetch_status(
            conn, "cpd_activities", activity_id, "logged", "CPD activity"
        )
        verifier = helpers.active_staff(conn, verified_by_staff_id)
        if verifier["role"] not in VERIFIER_ROLES:
            raise RuleError("CPD verifier must be a supervisor or coordinator")
        if verified_by_staff_id == activity["staff_id"]:
            raise RuleError("staff cannot verify their own CPD activity")
        if decision == "verified" and not str(activity["evidence_ref"]).strip():
            raise RuleError("verifying a CPD activity needs an evidence reference")
        if day < date.fromisoformat(str(activity["occurred_on"])):
            raise ValidationError("decision date cannot precede the activity date")
        helpers.update_audited(
            conn,
            actor,
            "cpd_activities",
            activity_id,
            f"cpd.activity.{decision}",
            status=decision,
            verified_by_staff_id=verified_by_staff_id,
            decided_on=day.isoformat(),
            decision_note=note,
            audit_detail=note[:120],
        )
        return activity_detail(conn, activity_id)


list_activities = listing.row_lister(
    "cpd_activities|occurred_on DESC, id DESC|staff_id:int? status:str? requirement_id:int?",
    "*",
    ("eq:staff_id;choice:status;eq:requirement_id", ACTIVITY_STATUSES),
)


def goal_detail(conn: Conn, goal_id: int, *, as_of: date | None = None) -> Record:
    goal = helpers.fetch_dict(conn, "cpd_goals", goal_id)
    day = as_of or date.today()
    if goal["resolved_on"] and str(goal["resolved_on"]) > day.isoformat():
        # Resolved after the as-of day: on that day it was still open.
        goal["status"] = "open"
        goal["resolved_on"] = None
    goal["overdue"] = goal["status"] == "open" and date.fromisoformat(str(goal["due_on"])) < day
    return goal


def add_goal(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    title: str,
    due_on: object,
    supervisor_staff_id: int | None = None,
    description: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.parse_date(due_on, "due_on")
    description = validation.optional_text(description, "description", max_len=2000)
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        if supervisor_staff_id is not None:
            supervisor = helpers.active_staff(conn, supervisor_staff_id)
            if supervisor_staff_id == staff_id:
                raise RuleError("a development goal supervisor cannot be the staff member")
            if supervisor["role"] not in VERIFIER_ROLES:
                raise RuleError("goal supervisor must be a supervisor or coordinator")
        goal_id = helpers.insert_audited(
            conn,
            actor,
            "cpd_goals",
            "cpd.goal.add",
            staff_id=staff_id,
            supervisor_staff_id=supervisor_staff_id,
            title=title,
            description=description,
            due_on=due.isoformat(),
            audit_detail=f"staff={staff_id}",
        )
        return goal_detail(conn, goal_id)


def resolve_goal(
    store: Store, actor: str, goal_id: int, *, status: str, evidence: str = "", on: object = None
) -> Record:
    actor, status = helpers.actor_choice(actor, status, "status", ("achieved", "missed", "dropped"))
    evidence = validation.optional_text(evidence, "evidence")
    if status in ("achieved", "dropped") and not evidence:
        raise ValidationError(f"marking a goal {status} needs evidence or a reason")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        helpers.fetch_status(conn, "cpd_goals", goal_id, "open", "CPD goal")
        helpers.update_audited(
            conn,
            actor,
            "cpd_goals",
            goal_id,
            f"cpd.goal.{status}",
            status=status,
            evidence=evidence,
            resolved_on=day.isoformat(),
            audit_detail=evidence[:120],
        )
        return goal_detail(conn, goal_id, as_of=day)


list_goals = listing.detail_lister(
    "cpd_goals|due_on, id|staff_id:int? status:str? as_of:object",
    goal_detail,
    ("day;eq:staff_id;choice:status", GOAL_STATUSES),
)


def _cpd_report_body(store: Store, day: date) -> Record:
    requirements = [r for r in list_requirements(store, as_of=day) if r["status"] == "active"]
    unmet: list[Record] = []
    for req in requirements:
        for progress in req["staff_progress"]:
            if not progress["met"]:
                unmet.append(
                    {
                        "requirement_id": req["id"],
                        "role": req["role"],
                        "ends_on": req["ends_on"],
                        "period_over": req["period_over"],
                        **progress,
                    }
                )
    # Pending and verified as they stood on the report day, matching
    # requirement progress: a later decision does not move either.
    pending = helpers.rows_dict(
        store.conn.execute(
            "SELECT * FROM cpd_activities WHERE occurred_on <= ?"
            " AND (status = 'logged' OR decided_on > ?)"
            " ORDER BY occurred_on DESC, id DESC",
            (day.isoformat(), day.isoformat()),
        ).fetchall()
    )
    for activity in pending:
        activity["status"] = "logged"
    goals = list_goals(store, as_of=day)
    overdue_goals = [g for g in goals if g["overdue"]]
    by_category = helpers.rows_dict(
        store.conn.execute(
            "SELECT category, COUNT(*) AS activities, COALESCE(SUM(minutes), 0) AS minutes"
            " FROM cpd_activities WHERE status = 'verified' AND occurred_on <= ?"
            " AND (decided_on IS NULL OR decided_on <= ?)"
            " GROUP BY category ORDER BY category",
            (day.isoformat(), day.isoformat()),
        ).fetchall()
    )
    ending_soon = [
        r
        for r in requirements
        if day <= date.fromisoformat(str(r["ends_on"])) <= day + timedelta(days=30)
    ]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "active_requirements": len(requirements),
            "staff_met": sum(int(r["staff_met"]) for r in requirements),
            "staff_unmet": len(unmet),
            "unmet_after_period_end": sum(1 for u in unmet if u["period_over"]),
            "pending_verification": len(pending),
            "open_goals": sum(1 for g in goals if g["status"] == "open"),
            "overdue_goals": len(overdue_goals),
            "requirements_ending_30d": len(ending_soon),
        },
        "unmet": unmet,
        "pending_verification": pending,
        "overdue_goals": overdue_goals,
        "verified_by_category": by_category,
        "requirements": requirements,
    }


cpd_report = listing.report_maker(_cpd_report_body)
