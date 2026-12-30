"""Display-screen-equipment workstation assessments and actions.

Operations only. An assessment records who assessed whose workstation,
the outcome, and a review due date derived from the assessment date
plus the review interval the clinic states on the assessment (its
own choice, required, never assumed).
Actions raised by an assessment carry an owner and a due date; an
action cannot be completed before it was raised, and an assessment
with open actions cannot be superseded silently -- the report names
overdue actions and staff whose latest assessment review is overdue
or who have never been assessed. Health detail never appears in
reports or CSV exports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .store import Store

OUTCOMES = ("satisfactory", "actions_required", "unsatisfactory")
ACTION_STATUSES = validation.COMPLETION_STATUSES


def assessment_detail(conn: entries.Conn, assessment_id: int) -> entries.Record:
    assessment = helpers.row_dict(helpers.get_row(conn, "dse_assessments", assessment_id))
    assessment["open_actions"] = helpers.row_count(
        conn, "dse_actions WHERE assessment_id = ? AND status = 'open'", (assessment_id,)
    )
    return assessment


def add_assessment(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    assessed_by_staff_id: int,
    review_interval_days: int,
    assessed_on: object = None,
    workstation_code: str = "",
    outcome: str = "satisfactory",
    health_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor, outcome, day, workstation_code = helpers.transition_inputs(
        actor,
        outcome,
        OUTCOMES,
        assessed_on,
        workstation_code,
        "outcome/assessed_on/workstation_code:60",
    )
    review_interval_days = validation.require_int(
        review_interval_days, "review_interval_days", minimum=1, maximum=3650
    )
    health_detail = validation.optional_text(health_detail, "health_detail", max_len=500)
    note = validation.optional_text(note, "note")
    if staff_id == assessed_by_staff_id:
        raise RuleError("a DSE assessment cannot be carried out by the same person")
    review_due = day + timedelta(days=review_interval_days)
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        helpers.active_staff(conn, assessed_by_staff_id)
        latest = conn.execute(
            "SELECT MAX(assessed_on) FROM dse_assessments WHERE staff_id = ?", (staff_id,)
        ).fetchone()[0]
        helpers.require_order(day, latest, "assessed_on cannot be before the latest assessment")
        assessment_id = helpers.insert_audited(
            conn,
            actor,
            "dse_assessments",
            "dse.assessment_add",
            "staff_id assessed_by_staff_id assessed_on workstation_code outcome "
            "review_due_on health_detail note",
            (
                staff_id,
                assessed_by_staff_id,
                day.isoformat(),
                workstation_code,
                outcome,
                review_due.isoformat(),
                health_detail,
                note,
            ),
            audit_detail=outcome,
        )
        return assessment_detail(conn, assessment_id)


def add_action(
    store: Store,
    actor: str,
    assessment_id: int,
    *,
    title: str,
    owner_staff_id: int,
    due_on: object,
    note: str = "",
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    due = validation.parse_date(due_on, "due_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        assessment = helpers.get_row(conn, "dse_assessments", assessment_id)
        helpers.active_staff(conn, owner_staff_id)
        helpers.require_order(
            due, assessment["assessed_on"], "due_on cannot be before the assessment date"
        )
        return helpers.insert_row(
            conn,
            actor,
            "dse_actions",
            "dse.action_add",
            "assessment_id title owner_staff_id due_on note",
            (assessment_id, title, owner_staff_id, due.isoformat(), note),
            audit_detail=title,
        )


def complete_action(
    store: Store, actor: str, action_id: int, *, completed_on: object = None, note: str = ""
) -> entries.Record:
    actor, day, note = helpers.actor_day_note(actor, completed_on, "completed_on", note)
    with store.write() as conn:
        action = helpers.get_row(conn, "dse_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"DSE action {action_id} is {action['status']}")
        assessment = helpers.get_row(conn, "dse_assessments", int(action["assessment_id"]))
        helpers.require_order(
            day, assessment["assessed_on"], "completed_on cannot be before the assessment date"
        )
        helpers.update_fields(
            conn,
            "dse_actions",
            action_id,
            "status completed_on note",
            ("completed", day.isoformat(), note or action["note"]),
        )
        helpers.audit(conn, actor, "dse.action_complete", "dse_actions", action_id, "")
        result = helpers.row_dict(helpers.get_row(conn, "dse_actions", action_id))
        result["days_late"] = max(0, entries.days_since(action, "due_on", day))
        return result


def cancel_action(store: Store, actor: str, action_id: int, *, note: str) -> entries.Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        action = helpers.get_row(conn, "dse_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"DSE action {action_id} is {action['status']}")
        helpers.update_fields(conn, "dse_actions", action_id, "status note", ("cancelled", note))
        return audit_row(conn, actor, "dse.action_cancel", "dse_actions", action_id)


def list_assessments(
    store: Store, *, staff_id: int | None = None, outcome: entries.OptText = None
) -> list[entries.Record]:
    result = listing.row_list(
        store,
        "dse_assessments|assessed_on, id",
        "id, staff_id, assessed_by_staff_id, assessed_on, workstation_code, outcome, review_due_on",
        (("choice", "outcome", outcome, OUTCOMES), ("parent", "staff_id", staff_id, "staff")),
    )
    for entry in result:
        entry["open_actions"] = assessment_detail(store.conn, int(entry["id"]))["open_actions"]
    return result


def list_actions(
    store: Store,
    *,
    assessment_id: int | None = None,
    status: entries.OptText = None,
    as_of: object = None,
) -> list[entries.Record]:
    result = listing.row_list(
        store,
        "dse_actions|due_on, id",
        "id, assessment_id, title, owner_staff_id, due_on, status, completed_on",
        (
            ("choice", "status", status, ACTION_STATUSES),
            ("day", as_of),
            ("parent", "assessment_id", assessment_id, "dse_assessments"),
        ),
    )
    day = validation.optional_date(as_of, "as_of") or date.today()
    for entry in result:
        entry["overdue"] = bool(
            entry["status"] == "open" and helpers.before_day(entry, "due_on", day)
        )
    return result


def dse_report(store: Store, *, as_of: object = None, due_within_days: int = 30) -> entries.Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.optional_date(as_of, "as_of") or date.today()
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    staff_rows = store.conn.execute("SELECT id FROM staff WHERE active = 1 ORDER BY id").fetchall()
    latest: list[entries.Record] = []
    never_assessed: list[int] = []
    for row in staff_rows:
        staff_id = int(row["id"])
        entry = store.conn.execute(
            "SELECT id, assessed_on, outcome, review_due_on FROM dse_assessments"
            " WHERE staff_id = ? ORDER BY assessed_on DESC, id DESC LIMIT 1",
            (staff_id,),
        ).fetchone()
        if entry is None:
            never_assessed.append(staff_id)
        else:
            latest.append(
                {
                    "staff_id": staff_id,
                    "assessment_id": int(entry["id"]),
                    "assessed_on": entry["assessed_on"],
                    "outcome": entry["outcome"],
                    "review_due_on": entry["review_due_on"],
                    "review_overdue": helpers.before_day(entry, "review_due_on", day),
                }
            )
    actions = list_actions(store, as_of=day)
    return {
        "as_of": day.isoformat(),
        "latest_by_staff": latest,
        "never_assessed_staff_ids": never_assessed,
        "review_overdue": entries.select(latest, "review_overdue"),
        "review_due_soon": [
            e for e in latest if day.isoformat() <= str(e["review_due_on"]) <= horizon
        ],
        "overdue_actions": entries.select(actions, "overdue"),
        "open_actions": entries.select(actions, "status=open"),
        "totals": {
            "active_staff": len(staff_rows),
            "assessed_staff": len(latest),
            "never_assessed": len(never_assessed),
            "review_overdue": entries.count(latest, "review_overdue"),
            "open_actions": entries.count(actions, "status=open"),
            "overdue_actions": entries.count(actions, "overdue"),
        },
    }
