"""Referral pathways mapping: agreed routes to partner services.

A pathway is the operational map for one issue area and entry point:
ordered steps, who owns each step, expected days, handoff method and
documents to send. Activation requires a complete route (a referral
step and a follow-up step) whose partner steps point at active
partners. Pathway uses link real referrals to the map so deviations,
timeliness and dead routes are visible instead of anecdotal.
"""

from datetime import date
from typing import Any

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import ConflictError, RuleError, StateError
from .store import Store

ENTRY_POINTS = ("intake", "outreach", "partner", "self_referral", "court", "other")
PATHWAY_STATUSES = ("draft", "active", "paused", "retired")
STEP_KINDS = ("triage", "screen", "refer", "partner_assessment", "service", "follow_up", "close")
RESPONSIBLE = ("clinic", "partner", "client", "joint")
USE_STATUSES = ("in_progress", "completed", "abandoned")


def create_pathway(
    store: Store,
    actor: str,
    *,
    name: object,
    issue_area: object = "other",
    entry_point: object = "intake",
    description: object = "",
    owner_staff_id: object = None,
    target_days: object = 30,
    review_on: object = None,
) -> entries.Record:
    actor, name_v = helpers.actor_text(actor, name, "name", 200)
    issue, entry = helpers.choice_pair(
        issue_area, "issue_area", validation.ISSUE_AREAS, entry_point, "entry_point", ENTRY_POINTS
    )
    desc = validation.optional_text(description, "description")
    target = validation.require_int(target_days, "target_days", minimum=1, maximum=730)
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id, "pathway owner")
        clash = conn.execute(
            "SELECT id FROM referral_pathways WHERE lower(name) = lower(?)", (name_v,)
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"referral pathway '{name_v}' already exists")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO referral_pathways (name, issue_area, entry_point, description,"
            " owner_staff_id, target_days, review_on, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                name_v,
                issue,
                entry,
                desc,
                owner_staff_id,
                target,
                entries.iso_or_none(review),
                now,
                now,
            ),
        )
        pathway_id = helpers.last_id(cursor)
        return audit_row(conn, actor, "pathway.created", "referral_pathways", pathway_id)


def add_step(
    store: Store,
    actor: str,
    *,
    pathway_id: object,
    title: object,
    step_kind: object = "refer",
    position: object = None,
    partner_id: object = None,
    responsible: object = "clinic",
    expected_days: object = 0,
    eligibility_note: object = "",
    handoff_method: object = "",
    required_documents: object = "",
) -> entries.Record:
    actor, title_v = helpers.actor_text(actor, title, "title", 200)
    kind, responsible_v = helpers.choice_pair(
        step_kind, "step_kind", STEP_KINDS, responsible, "responsible", RESPONSIBLE
    )
    expected = validation.require_int(expected_days, "expected_days", minimum=0, maximum=365)
    pos = (
        validation.require_int(position, "position", minimum=1, maximum=100)
        if position is not None
        else None
    )
    eligibility = validation.optional_text(eligibility_note, "eligibility_note", max_len=500)
    handoff = validation.optional_text(handoff_method, "handoff_method", max_len=200)
    documents = validation.optional_text(required_documents, "required_documents", max_len=500)
    if kind in ("refer", "partner_assessment", "service") and partner_id is None:
        raise RuleError(f"a {kind} step requires a partner_id")
    with store.write() as conn:
        pathway = helpers.get_row(conn, "referral_pathways", pathway_id)
        helpers.require_status(
            pathway, "!retired", StateError, "steps cannot be added to a retired pathway"
        )
        helpers.check_ref(conn, "partners", partner_id)
        if pos is None:
            row = conn.execute(
                "SELECT COALESCE(MAX(position), 0) AS top FROM referral_pathway_steps"
                " WHERE pathway_id = ?",
                (pathway_id,),
            ).fetchone()
            pos = int(row["top"]) + 1
        clash = conn.execute(
            "SELECT id FROM referral_pathway_steps WHERE pathway_id = ? AND position = ?",
            (pathway_id, pos),
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"pathway already has a step at position {pos}")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO referral_pathway_steps (pathway_id, position, step_kind, title,"
            " partner_id, responsible, expected_days, eligibility_note, handoff_method,"
            " required_documents, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pathway_id,
                pos,
                kind,
                title_v,
                partner_id,
                responsible_v,
                expected,
                eligibility,
                handoff,
                documents,
                now,
                now,
            ),
        )
        step_id = helpers.last_id(cursor)
        return audit_row(conn, actor, "pathway.step_added", "referral_pathway_steps", step_id)


def remove_step(store: Store, actor: str, step_id: object) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        step = helpers.get_row(conn, "referral_pathway_steps", step_id)
        pathway = helpers.get_row(conn, "referral_pathways", step["pathway_id"])
        helpers.require_status(
            pathway,
            "!active",
            StateError,
            "pause the pathway before removing steps from the live route",
        )
        conn.execute("DELETE FROM referral_pathway_steps WHERE id = ?", (step_id,))
        helpers.audit(
            conn, actor, "pathway.step_removed", "referral_pathway_steps", int(step["id"])
        )
        return {"removed_step_id": int(step["id"]), "pathway_id": int(step["pathway_id"])}


def _steps(conn: Any, pathway_id: object) -> list[entries.Record]:
    rows = conn.execute(
        "SELECT s.*, p.organisation AS partner_name, p.active AS partner_active"
        " FROM referral_pathway_steps s LEFT JOIN partners p ON p.id = s.partner_id"
        " WHERE s.pathway_id = ? ORDER BY s.position",
        (pathway_id,),
    ).fetchall()
    return helpers.rows_dict(rows)


def pathway_readiness(store: Store, pathway_id: object) -> entries.Record:
    pathway = helpers.row_dict(helpers.get_row(store.conn, "referral_pathways", pathway_id))
    steps = _steps(store.conn, pathway_id)
    blockers: entries.StrList = []
    kinds = [str(s["step_kind"]) for s in steps]
    if len(steps) < 2:
        blockers.append("pathway needs at least two steps")
    if "refer" not in kinds:
        blockers.append("pathway has no refer step")
    if "follow_up" not in kinds:
        blockers.append("pathway has no follow_up step")
    positions = [int(s["position"]) for s in steps]
    if positions != list(range(1, len(steps) + 1)):
        blockers.append("step positions must run 1..n without gaps")
    for step in steps:
        if step["partner_id"] is not None and not step["partner_active"]:
            blockers.append(f"step {step['position']} partner is inactive")
        if step["step_kind"] == "refer" and not step["handoff_method"]:
            blockers.append(f"refer step {step['position']} has no handoff method")
    expected_total = sum(int(s["expected_days"]) for s in steps)
    if expected_total > int(pathway["target_days"]):
        blockers.append(
            f"expected step days {expected_total} exceed target {pathway['target_days']}"
        )
    return {
        "pathway": pathway,
        "steps": steps,
        "expected_total_days": expected_total,
        "blockers": blockers,
        "ready": not blockers,
    }


def transition_pathway(
    store: Store,
    actor: str,
    pathway_id: object,
    *,
    to_status: object,
    on: object = None,
    review_on: object = None,
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(
        actor, to_status, PATHWAY_STATUSES, on, "status/on"
    )
    validation.require_not_future(day, "on")
    next_review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    with store.write() as conn:
        row = helpers.get_row(conn, "referral_pathways", pathway_id)
        allowed = {
            "draft": {"active", "retired"},
            "active": {"paused", "retired"},
            "paused": {"active", "retired"},
            "retired": set(),
        }
        if status not in allowed[str(row["status"])]:
            raise StateError(f"pathway cannot move {row['status']} -> {status}")
        if status == "active":
            readiness = pathway_readiness(store, pathway_id)
            if not readiness["ready"]:
                raise RuleError(
                    "pathway is not ready to activate: " + "; ".join(readiness["blockers"])
                )
            if row["owner_staff_id"] is None:
                raise RuleError("activating a pathway requires an owner")
        if status == "retired":
            live = helpers.row_count(
                conn, "pathway_uses WHERE pathway_id = ? AND status = 'in_progress'", (pathway_id,)
            )
            if live:
                raise RuleError(f"cannot retire a pathway with {live} in-progress use(s)")
        helpers.update_fields(
            conn,
            "referral_pathways",
            pathway_id,
            status=status,
            last_reviewed_on=day.isoformat() if status == "active" else row["last_reviewed_on"],
            review_on=next_review.isoformat() if next_review else row["review_on"],
        )
        helpers.audit(
            conn, actor, "pathway.transition", "referral_pathways", int(row["id"]), status
        )
        return helpers.row_dict(helpers.get_row(conn, "referral_pathways", pathway_id))


def review_pathway(
    store: Store, actor: str, pathway_id: object, *, review_on: object, on: object = None
) -> entries.Record:
    actor, next_review = helpers.actor_date(actor, review_on, "review_on")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    if next_review <= day:
        raise RuleError("next review date must be after the review date")
    with store.write() as conn:
        row = helpers.get_row(conn, "referral_pathways", pathway_id)
        helpers.require_status(row, "!retired", StateError, "a retired pathway cannot be reviewed")
        helpers.update_fields(
            conn, "referral_pathways", pathway_id, last_reviewed_on=day, review_on=next_review
        )
        helpers.audit(conn, actor, "pathway.reviewed", "referral_pathways", int(row["id"]))
        return helpers.row_dict(helpers.get_row(conn, "referral_pathways", pathway_id))


list_pathways = listing.row_lister(
    "referral_pathways p|p.id|status:object issue_area:object",
    "p.*, (SELECT COUNT(*) FROM referral_pathway_steps s WHERE s.pathway_id = p.id) "
    "AS step_count, (SELECT COUNT(*) FROM pathway_uses u WHERE u.pathway_id = p.id) "
    "AS use_count",
    (
        "choice:p.status:status;choice:p.issue_area:issue_area",
        PATHWAY_STATUSES,
        validation.ISSUE_AREAS,
    ),
)


def start_use(
    store: Store,
    actor: str,
    *,
    pathway_id: object,
    referral_id: object = None,
    intake_id: object = None,
    started_on: object = None,
) -> entries.Record:
    actor, day = helpers.actor_day(actor, started_on, "started_on")
    validation.require_not_future(day, "started_on")
    if referral_id is None and intake_id is None:
        raise RuleError("a pathway use requires a referral_id or an intake_id")
    with store.write() as conn:
        pathway = helpers.get_row(conn, "referral_pathways", pathway_id)
        helpers.require_status(
            pathway, "active", StateError, "pathway uses require an active pathway"
        )
        if referral_id is not None:
            referral = helpers.get_row(conn, "referrals", referral_id)
            if intake_id is None:
                intake_id = referral["intake_id"]
            existing = conn.execute(
                "SELECT id FROM pathway_uses WHERE referral_id = ?", (referral_id,)
            ).fetchone()
            if existing is not None:
                raise ConflictError("referral is already tracked on a pathway")
            step_partners = {
                int(s["partner_id"])
                for s in _steps(conn, pathway_id)
                if s["partner_id"] is not None
            }
            if (
                referral["partner_id"] is not None
                and int(referral["partner_id"]) not in step_partners
            ):
                raise RuleError(
                    "referral partner is not on this pathway; record a deviation route instead"
                )
        if intake_id is not None:
            intake = helpers.get_row(conn, "intakes", intake_id)
            if str(intake["issue_area"]) != str(pathway["issue_area"]):
                raise RuleError(
                    f"intake issue {intake['issue_area']} does not match pathway"
                    f" issue {pathway['issue_area']}"
                )
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO pathway_uses (pathway_id, referral_id, intake_id, started_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (pathway_id, referral_id, intake_id, day.isoformat(), now, now),
        )
        use_id = helpers.last_id(cursor)
        return audit_row(conn, actor, "pathway.use_started", "pathway_uses", use_id)


def advance_use(
    store: Store,
    actor: str,
    use_id: object,
    *,
    to_position: object = None,
    to_status: object = None,
    on: object = None,
    outcome: object = "",
    deviation_reason: object = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    outcome_v = validation.optional_text(outcome, "outcome", max_len=500)
    deviation = validation.optional_text(deviation_reason, "deviation_reason", max_len=500)
    status = (
        validation.require_choice(to_status, "status", USE_STATUSES)
        if to_status is not None
        else None
    )
    position = (
        validation.require_int(to_position, "to_position", minimum=1, maximum=100)
        if to_position is not None
        else None
    )
    if position is None and status is None:
        raise RuleError("advance requires to_position and/or to_status")
    with store.write() as conn:
        row = helpers.get_row(conn, "pathway_uses", use_id)
        helpers.require_status(
            row, "in_progress", StateError, "only in-progress pathway uses can advance"
        )
        steps = _steps(conn, row["pathway_id"])
        top = max((int(s["position"]) for s in steps), default=0)
        current = int(row["current_step_position"])
        new_position = current
        if position is not None:
            if position <= current:
                raise RuleError("pathway uses only move forward")
            if position > top:
                raise RuleError(f"pathway has {top} step(s); position {position} does not exist")
            if position > current + 1 and not deviation:
                raise RuleError("skipping pathway steps requires a deviation_reason")
            new_position = position
        new_status = status or "in_progress"
        if new_status == "completed":
            if new_position < top and not deviation:
                raise RuleError("completing before the final step requires a deviation_reason")
            if not outcome_v:
                raise RuleError("completing a pathway use requires an outcome")
        if new_status == "abandoned" and not (outcome_v or deviation):
            raise RuleError("abandoning a pathway use requires an outcome or deviation reason")
        if day.isoformat() < str(row["started_on"]):
            raise RuleError("completion date is before the use started")
        helpers.update_fields(
            conn,
            "pathway_uses",
            use_id,
            current_step_position=new_position,
            status=new_status,
            completed_on=day.isoformat() if new_status != "in_progress" else None,
            outcome=outcome_v or row["outcome"],
            deviation_reason=deviation or row["deviation_reason"],
        )
        helpers.audit(
            conn, actor, "pathway.use_advanced", "pathway_uses", int(row["id"]), new_status
        )
        return helpers.row_dict(helpers.get_row(conn, "pathway_uses", use_id))


list_uses = listing.row_lister(
    "pathway_uses|id|pathway_id:object status:object",
    "*",
    ("parent:pathway_id:referral_pathways;choice:status", USE_STATUSES),
)


from .pathways_report import clone_pathway as clone_pathway, pathway_report as pathway_report  # noqa: E402
