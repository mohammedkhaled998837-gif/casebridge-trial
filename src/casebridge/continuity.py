"""Business continuity exercises and their follow-up actions.

Operations only. Each exercise records a scenario, who led it, how
many took part and how long recovery took. Findings spawn actions
with a named owner and due date; an action stays open (and overdue
once past due) until completed with a date. Findings and action
detail never appear in reports.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

SCENARIOS = ("power_loss", "fire", "flood", "it_outage", "staff_absence", "other")
OUTCOMES = ("completed", "partial", "failed")
ACTION_STATUSES = ("open", "completed", "dropped")


def exercise_detail(conn: Conn, exercise_id: int) -> Record:
    exercise = helpers.row_dict(helpers.get_row(conn, "continuity_exercises", exercise_id))
    by_status = helpers.group_counts(
        conn, "status", "continuity_actions WHERE exercise_id = ?", (exercise_id,)
    )
    exercise["actions_open"] = by_status.get("open", 0)
    exercise["actions_completed"] = by_status.get("completed", 0)
    return exercise


def record_exercise(
    store: Store,
    actor: str,
    *,
    reference: str,
    led_by_staff_id: int,
    scenario: str = "power_loss",
    exercised_on: object = None,
    participants: int = 1,
    recovery_minutes: int | None = None,
    outcome: str = "completed",
    findings_detail: str = "",
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=60).upper()
    scenario = validation.require_choice(scenario, "scenario", SCENARIOS)
    outcome = validation.require_choice(outcome, "outcome", OUTCOMES)
    participants = validation.require_int(participants, "participants", minimum=1, maximum=10000)
    if recovery_minutes is not None:
        recovery_minutes = validation.require_int(recovery_minutes, "recovery_minutes", 0, 100000)
    if outcome == "failed" and not findings_detail:
        raise ValidationError("a failed exercise requires findings")
    day = (
        validation.require_not_future(
            validation.parse_date(exercised_on, "exercised_on"), "exercised_on"
        )
        if exercised_on is not None
        else date.today()
    )
    findings_detail = validation.optional_text(findings_detail, "findings_detail")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, led_by_staff_id)
        if conn.execute(
            "SELECT id FROM continuity_exercises WHERE reference = ?", (reference,)
        ).fetchone():
            raise RuleError(f"continuity exercise {reference} already exists")
        exercise_id = helpers.insert_audited(
            conn,
            actor,
            "continuity_exercises",
            "continuity_exercise.record",
            reference=reference,
            scenario=scenario,
            exercised_on=day.isoformat(),
            led_by_staff_id=led_by_staff_id,
            participants=participants,
            recovery_minutes=recovery_minutes,
            outcome=outcome,
            findings_detail=findings_detail,
            note=note,
            audit_detail=reference,
        )
        return exercise_detail(conn, exercise_id)


def add_action(
    store: Store,
    actor: str,
    exercise_id: int,
    *,
    owner_staff_id: int,
    action_detail: str,
    due_on: object,
    note: str = "",
) -> Record:
    actor, action_detail = helpers.actor_text(actor, action_detail, "action_detail", 500)
    due, note = helpers.date_note(due_on, "due_on", note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, owner_staff_id)
        exercise = helpers.get_row(conn, "continuity_exercises", exercise_id)
        if due.isoformat() < str(exercise["exercised_on"]):
            raise ValidationError("due_on cannot be before the exercise date")
        action_id = helpers.insert_audited(
            conn,
            actor,
            "continuity_actions",
            "continuity_action.add",
            exercise_id=exercise_id,
            owner_staff_id=owner_staff_id,
            action_detail=action_detail,
            due_on=due.isoformat(),
            note=note,
        )
        return action_detail_row(conn, action_id)


def action_detail_row(conn: Conn, action_id: int, *, as_of: date | None = None) -> Record:
    action, day = helpers.detail_row(conn, "continuity_actions", action_id, as_of)
    action["overdue"] = bool(action["status"] == "open" and str(action["due_on"]) < day.isoformat())
    return action


def complete_action(
    store: Store, actor: str, action_id: int, *, completed_on: object = None, note: str = ""
) -> Record:
    actor, day, note = helpers.actor_day_note(actor, completed_on, "completed_on", note)
    validation.require_not_future(day, "completed_on")
    with store.write() as conn:
        action = helpers.get_row(conn, "continuity_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"continuity action {action_id} is {action['status']}")
        helpers.update_fields(
            conn,
            "continuity_actions",
            action_id,
            status="completed",
            completed_on=day.isoformat(),
            note=note,
        )
        return audited(
            conn,
            actor,
            "continuity_action.complete",
            "continuity_actions",
            action_id,
            action_detail_row,
        )


def drop_action(store: Store, actor: str, action_id: int, *, note: str) -> Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        action = helpers.get_row(conn, "continuity_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"continuity action {action_id} is {action['status']}")
        helpers.update_fields(conn, "continuity_actions", action_id, status="dropped", note=note)
        return audited(
            conn,
            actor,
            "continuity_action.drop",
            "continuity_actions",
            action_id,
            action_detail_row,
        )


list_exercises = listing.detail_lister(
    "continuity_exercises|exercised_on, id|scenario:str? outcome:str?",
    exercise_detail,
    ("choice:scenario;choice:outcome", SCENARIOS, OUTCOMES),
)


list_actions = listing.detail_lister(
    "continuity_actions|due_on, id|exercise_id:int? status:str? as_of:object",
    action_detail_row,
    ("choice:status;day;parent:exercise_id:continuity_exercises", ACTION_STATUSES),
)


def _continuity_report_body(store: Store, day: date) -> Record:
    exercises = [
        helpers.project(
            e,
            "exercise_id=id reference scenario exercised_on participants recovery_minutes "
            "outcome actions_open actions_completed",
        )
        for e in list_exercises(store)
    ]
    actions = list_actions(store, as_of=day)
    last_by_scenario: dict[str, str] = {}
    for e in exercises:
        last_by_scenario[str(e["scenario"])] = str(e["exercised_on"])
    return {
        "as_of": day.isoformat(),
        "exercises": exercises,
        "open_actions": [
            helpers.project(a, "action_id=id exercise_id owner_staff_id due_on overdue")
            for a in actions
            if a["status"] == "open"
        ],
        "overdue_actions": [
            {"action_id": a["id"], "exercise_id": a["exercise_id"], "due_on": a["due_on"]}
            for a in actions
            if a["overdue"]
        ],
        "last_exercised_by_scenario": last_by_scenario,
        "never_exercised_scenarios": [s for s in SCENARIOS if s not in last_by_scenario],
    }


continuity_report = listing.report_maker(_continuity_report_body)
