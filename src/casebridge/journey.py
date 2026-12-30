"""Client journey mapping: stages, touchpoints, pain points.

A journey map describes the intended stages a person passes through
(first contact, screening, waiting, advice session, referral, closure)
with a target duration and owner per stage. Touchpoints record what
actually happened for a person — channel, wait and friction — without
recording case substance. Pain points turn repeated friction into
owned improvement actions. The report also derives real stage
durations from intakes, matters and referrals already on record.
"""

from . import entries, helpers, listing, validation
from .errors import ConflictError, RuleError, StateError
from .store import Store

MAP_STATUSES = ("draft", "active", "retired")
CHANNELS = ("in_person", "phone", "video", "online", "sms", "letter", "partner", "other")
SEVERITIES = validation.SEVERITIES
PAIN_STATUSES = ("open", "in_progress", "resolved", "dropped")

DEFAULT_STAGES = (
    ("first_contact", "phone", 2, "intake_worker"),
    ("screening", "in_person", 7, "intake_worker"),
    ("waiting", "sms", 30, "coordinator"),
    ("advice_session", "in_person", 14, "attorney"),
    ("referral", "partner", 21, "coordinator"),
    ("closure", "letter", 7, "attorney"),
)


def create_map(
    store: Store,
    actor: str,
    *,
    name: object,
    persona: object = "",
    issue_area: object = "other",
    owner_staff_id: object = None,
    review_on: object = None,
    seed_default_stages: object = False,
) -> entries.Record:
    actor, name_v = helpers.actor_text(actor, name, "name", 200)
    persona_v = validation.optional_text(persona, "persona", max_len=500)
    issue = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    review = validation.optional_date(review_on, "review_on")
    if not isinstance(seed_default_stages, bool):
        raise RuleError("seed_default_stages must be a boolean")
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id, "journey map owner")
        clash = helpers.first_row(
            conn, "SELECT id FROM journey_maps WHERE lower(name) = lower(?)", (name_v,)
        )
        if clash is not None:
            raise ConflictError(f"journey map '{name_v}' already exists")
        map_id = helpers.insert_audited(
            conn,
            actor,
            "journey_maps",
            "journey.map_created",
            "name persona issue_area owner_staff_id review_on",
            (name_v, persona_v, issue, owner_staff_id, entries.iso_or_none(review)),
        )
        if seed_default_stages:
            for position, (stage_name, channel, target, role) in enumerate(DEFAULT_STAGES, 1):
                add_stage(
                    store,
                    actor,
                    map_id=map_id,
                    name=stage_name,
                    position=position,
                    channel=channel,
                    target_days=target,
                    owner_role=role,
                )
        return helpers.fetch_dict(conn, "journey_maps", map_id)


def add_stage(
    store: Store,
    actor: str,
    *,
    map_id: object,
    name: object,
    position: object = None,
    channel: object = "in_person",
    target_days: object = 0,
    owner_role: object = "",
    success_criteria: object = "",
    friction_risks: object = "",
) -> entries.Record:
    actor, name_v = helpers.actor_text(actor, name, "name", 100)
    channel_v, target = helpers.choice_int(
        channel, "channel", CHANNELS, target_days, "target_days", 0, 365
    )
    role = validation.optional_text(owner_role, "owner_role", max_len=100)
    success = validation.optional_text(success_criteria, "success_criteria", max_len=500)
    risks = validation.optional_text(friction_risks, "friction_risks", max_len=500)
    pos = (
        validation.require_int(position, "position", minimum=1, maximum=50)
        if position is not None
        else None
    )
    with store.write() as conn:
        journey_map = helpers.get_row(conn, "journey_maps", map_id)
        if journey_map["status"] == "retired":
            raise StateError("stages cannot be added to a retired journey map")
        if pos is None:
            row = helpers.must_row(
                conn,
                "SELECT COALESCE(MAX(position), 0) AS top FROM journey_stages WHERE map_id = ?",
                (map_id,),
            )
            pos = int(row["top"]) + 1
        clash = helpers.first_row(
            conn,
            "SELECT id FROM journey_stages WHERE map_id = ?"
            " AND (position = ? OR lower(name) = lower(?))",
            (map_id, pos, name_v),
        )
        if clash is not None:
            raise ConflictError("journey map already has that stage position or name")
        return helpers.insert_row(
            conn,
            actor,
            "journey_stages",
            "journey.stage_added",
            "map_id position name channel target_days owner_role success_criteria friction_risks",
            (map_id, pos, name_v, channel_v, target, role, success, risks),
        )


def transition_map(
    store: Store,
    actor: str,
    map_id: object,
    *,
    to_status: object,
    on: object = None,
    review_on: object = None,
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(actor, to_status, MAP_STATUSES, on, "status/on")
    validation.require_not_future(day, "on")
    next_review = validation.optional_date(review_on, "review_on")
    with store.write() as conn:
        row = helpers.get_row(conn, "journey_maps", map_id)
        allowed = helpers.transitions("draft>active,retired;active>retired;retired>")
        helpers.check_transition(row["status"], allowed, status, "journey map")
        if status == "active":
            stages = helpers.row_count(conn, "journey_stages WHERE map_id = ?", (map_id,))
            if stages < 3:
                raise RuleError("activating a journey map requires at least three stages")
            if row["owner_staff_id"] is None:
                raise RuleError("activating a journey map requires an owner")
            positions = [
                int(r["position"])
                for r in conn.execute(
                    "SELECT position FROM journey_stages WHERE map_id = ? ORDER BY position",
                    (map_id,),
                ).fetchall()
            ]
            if positions != list(range(1, len(positions) + 1)):
                raise RuleError("stage positions must run 1..n without gaps")
        return helpers.update_row(
            conn,
            actor,
            "journey_maps",
            int(row["id"]),
            "journey.map_transition",
            "status last_reviewed_on review_on",
            (
                status,
                day.isoformat() if status == "active" else row["last_reviewed_on"],
                next_review.isoformat() if next_review else row["review_on"],
            ),
            audit_detail=status,
        )


list_maps = listing.row_lister(
    "journey_maps m|m.id|status:object",
    "m.*, (SELECT COUNT(*) FROM journey_stages s WHERE s.map_id = m.id) AS stage_count, "
    "(SELECT COUNT(*) FROM journey_pain_points p WHERE p.map_id = m.id "
    "AND p.status IN ('open', 'in_progress')) AS open_pain_points",
    (("choice", "m.status", "status", MAP_STATUSES, "status"),),
)


def show_map(store: Store, map_id: object) -> entries.Record:
    journey_map = helpers.fetch_dict(store.conn, "journey_maps", map_id)
    stages = helpers.select_rows(
        store.conn, "journey_stages WHERE map_id = ? ORDER BY position", (map_id,)
    )
    pain = helpers.select_rows(
        store.conn, "journey_pain_points WHERE map_id = ? ORDER BY id", (map_id,)
    )
    return {
        "map": journey_map,
        "stages": stages,
        "total_target_days": sum(int(s["target_days"]) for s in stages),
        "pain_points": pain,
    }


def record_touchpoint(
    store: Store,
    actor: str,
    *,
    person_id: object,
    occurred_on: object,
    intake_id: object = None,
    matter_id: object = None,
    stage_id: object = None,
    stage_name: object = "",
    channel: object = "in_person",
    wait_days: object = 0,
    friction_score: object = None,
    outcome: object = "",
    note: object = "",
) -> entries.Record:
    actor, day = helpers.actor_date(actor, occurred_on, "occurred_on")
    validation.require_not_future(day, "occurred_on")
    channel_v, wait = helpers.choice_int(
        channel, "channel", CHANNELS, wait_days, "wait_days", 0, 3650
    )
    friction = (
        validation.require_int(friction_score, "friction_score", minimum=1, maximum=5)
        if friction_score is not None
        else None
    )
    stage_name_v = validation.optional_text(stage_name, "stage_name", max_len=100)
    outcome_v = validation.optional_text(outcome, "outcome", max_len=500)
    note_v = validation.optional_text(note, "note", max_len=500)
    with store.write() as conn:
        helpers.get_row(conn, "persons", person_id)
        if intake_id is not None:
            intake = helpers.get_row(conn, "intakes", intake_id)
            if int(intake["person_id"]) != int(str(person_id)):
                raise RuleError("intake belongs to a different person")
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if int(matter["person_id"]) != int(str(person_id)):
                raise RuleError("matter belongs to a different person")
        if stage_id is not None:
            stage = helpers.get_row(conn, "journey_stages", stage_id)
            stage_name_v = stage_name_v or str(stage["name"])
        if not stage_name_v:
            raise RuleError("a touchpoint requires a stage_id or a stage_name")
        return helpers.insert_row(
            conn,
            actor,
            "journey_touchpoints",
            "journey.touchpoint_recorded",
            "person_id intake_id matter_id stage_id stage_name channel occurred_on "
            "wait_days friction_score outcome note",
            (
                person_id,
                intake_id,
                matter_id,
                stage_id,
                stage_name_v,
                channel_v,
                day.isoformat(),
                wait,
                friction,
                outcome_v,
                note_v,
            ),
        )


def person_journey(store: Store, person_id: object) -> entries.Record:
    person = helpers.fetch_dict(store.conn, "persons", person_id)
    touchpoints = helpers.select_rows(
        store.conn, "journey_touchpoints WHERE person_id = ? ORDER BY occurred_on, id", (person_id,)
    )
    intakes = helpers.query_dicts(
        store.conn,
        "SELECT id, issue_area, status, received_on FROM intakes WHERE person_id = ?"
        " ORDER BY received_on, id",
        (person_id,),
    )
    matters = helpers.query_dicts(
        store.conn,
        "SELECT id, title, status, opened_on, closed_on FROM matters WHERE person_id = ?"
        " ORDER BY opened_on, id",
        (person_id,),
    )
    frictions = [int(t["friction_score"]) for t in touchpoints if t["friction_score"] is not None]
    return {
        "person_id": person["id"],
        "touchpoints": touchpoints,
        "intakes": intakes,
        "matters": matters,
        "total_wait_days": sum(int(t["wait_days"]) for t in touchpoints),
        "mean_friction": round(sum(frictions) / len(frictions), 2) if frictions else None,
        "high_friction_touchpoints": sum(1 for f in frictions if f >= 4),
    }


def create_pain_point(
    store: Store,
    actor: str,
    *,
    map_id: object,
    title: object,
    stage_id: object = None,
    severity: object = "medium",
    evidence_count: object = 1,
    owner_staff_id: object = None,
    due_on: object = None,
) -> entries.Record:
    actor, title_v = helpers.actor_text(actor, title, "title", 200)
    severity_v, evidence = helpers.choice_int(
        severity, "severity", SEVERITIES, evidence_count, "evidence_count", 1, 100000
    )
    due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        helpers.get_row(conn, "journey_maps", map_id)
        if stage_id is not None:
            stage = helpers.get_row(conn, "journey_stages", stage_id)
            if int(stage["map_id"]) != int(str(map_id)):
                raise RuleError("stage belongs to a different journey map")
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id, "pain point owner")
        if severity_v in ("high", "critical") and owner_staff_id is None:
            raise RuleError("high/critical pain points require an owner")
        return helpers.insert_row(
            conn,
            actor,
            "journey_pain_points",
            "journey.pain_point_created",
            "map_id stage_id title severity evidence_count owner_staff_id due_on",
            (
                map_id,
                stage_id,
                title_v,
                severity_v,
                evidence,
                owner_staff_id,
                entries.iso_or_none(due),
            ),
        )


def transition_pain_point(
    store: Store,
    actor: str,
    pain_point_id: object,
    *,
    to_status: object,
    resolution: object = "",
    evidence: object = "",
) -> entries.Record:
    actor, status, resolution_v = helpers.actor_choice_note(
        actor, to_status, "status", PAIN_STATUSES, resolution, note_field="resolution"
    )
    evidence_v = validation.optional_text(evidence, "evidence")
    with store.write() as conn:
        row = helpers.get_row(conn, "journey_pain_points", pain_point_id)
        allowed = helpers.transitions(
            "open>in_progress,resolved,dropped;in_progress>resolved,dropped,open;resolved>;dropped>"
        )
        helpers.check_transition(row["status"], allowed, status, "pain point")
        if status == "resolved" and not (resolution_v and evidence_v):
            raise RuleError("resolving a pain point requires a resolution and evidence")
        if status == "dropped" and not resolution_v:
            raise RuleError("dropping a pain point requires a recorded reason")
        return helpers.update_row(
            conn,
            actor,
            "journey_pain_points",
            int(row["id"]),
            "journey.pain_point_transition",
            "status resolution evidence",
            (status, resolution_v or row["resolution"], evidence_v or row["evidence"]),
            audit_detail=status,
        )


list_pain_points = listing.row_lister(
    "journey_pain_points|id|status:object map_id:object",
    "*",
    (("choice", "status", "status", PAIN_STATUSES), ("parent", "map_id", "map_id", "journey_maps")),
)


from .journey_report import clone_map as clone_map, journey_report as journey_report  # noqa: E402
