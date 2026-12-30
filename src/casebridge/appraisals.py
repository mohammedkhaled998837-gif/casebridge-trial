"""Staff appraisal cycles, reviews and objectives.

Operations only. An appraisal cycle covers a period with a due date;
each staff member gets at most one appraisal per cycle, reviewed by
a supervisor or coordinator who is never the staff member
themselves. The overall rating is the reviewer's recorded judgement
from a fixed scale — Casebridge never scores, ranks or compares
anyone itself. Summaries and progress notes are personnel records:
they never export as a CSV register and never enter audit details.
"""

from collections.abc import Callable
from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

CYCLE_STATUSES: tuple[str, ...] = validation.DRAFT_OPEN_CLOSED
CYCLE_TRANSITIONS = helpers.transitions("draft>open,closed;open>closed;closed>")
APPRAISAL_STATUSES: tuple[str, ...] = ("scheduled", "self_review", "held", "completed", "cancelled")
RATINGS: tuple[str, ...] = ("exceeds", "meets", "developing", "below")
OBJECTIVE_STATUSES: tuple[str, ...] = (
    "open",
    "achieved",
    "partially_achieved",
    "not_achieved",
    "carried_over",
)
REVIEWER_ROLES = validation.LEAD_ROLES


def appraisal_detail(conn: helpers.Conn, appraisal_id: int) -> helpers.Record:
    appraisal = helpers.row_dict(helpers.get_row(conn, "appraisals", appraisal_id))
    cycle = helpers.get_row(conn, "appraisal_cycles", helpers.row_int(appraisal, "cycle_id"))
    appraisal["cycle_code"] = helpers.row_text(cycle, "code")
    appraisal["cycle_due_on"] = helpers.row_text(cycle, "due_on")
    appraisal["staff_name"] = str(
        helpers.get_row(conn, "staff", helpers.row_int(appraisal, "staff_id"))["name"]
    )
    appraisal["reviewer_name"] = str(
        helpers.get_row(conn, "staff", helpers.row_int(appraisal, "reviewer_staff_id"))["name"]
    )
    objectives = helpers.select_rows(
        conn, "appraisal_objectives WHERE appraisal_id = ? ORDER BY sort_order, id", (appraisal_id,)
    )
    appraisal.update(
        objectives=objectives,
        objective_count=len(objectives),
        open_objectives=helpers.count(objectives, "status=open"),
        weight_total_pct=helpers.total(objectives, "weight_pct"),
    )
    return appraisal


def _present_appraisal_as_of(appraisal: helpers.Record, day: date) -> None:
    """Show the appraisal as it stood on ``day``, not as it stands now.

    A review held after the day had not happened then, so its rating
    and summary were not recorded yet and the appraisal was still
    scheduled or in self-review. Completion and cancellation carry
    no recorded day, so a completed appraisal whose review was held
    by the day keeps its status; no day is invented for either.
    """
    if appraisal["self_review_on"] and str(appraisal["self_review_on"]) > day.isoformat():
        appraisal["self_review_on"] = None
    if appraisal["held_on"] and str(appraisal["held_on"]) > day.isoformat():
        appraisal["status"] = "self_review" if appraisal["self_review_on"] else "scheduled"
        appraisal["held_on"] = None
        appraisal["overall_rating"] = None
        appraisal["summary"] = ""


def _cycle_flags(conn: helpers.Conn, cycle: helpers.Record, day: date, cycle_id: int) -> None:
    appraisals = [
        appraisal_detail(conn, helpers.row_int(r, "id"))
        for r in conn.execute(
            "SELECT id FROM appraisals WHERE cycle_id = ? ORDER BY id", (cycle_id,)
        ).fetchall()
    ]
    for appraisal in appraisals:
        _present_appraisal_as_of(appraisal, day)
    cycle.update(
        appraisals=appraisals,
        appraisal_count=len(appraisals),
        completed=helpers.count(appraisals, "status=completed"),
    )
    live = helpers.select(appraisals, "status!=cancelled")
    cycle["completion_rate"] = round(cycle["completed"] / len(live), 3) if live else None
    cycle["overdue"] = bool(
        cycle["status"] == "open"
        and helpers.row_text(cycle, "due_on") < day.isoformat()
        and any(a["status"] not in ("completed", "cancelled") for a in appraisals)
    )
    covered = {helpers.row_int(a, "staff_id") for a in live}
    cycle["staff_without_appraisal"] = [
        {
            "id": helpers.row_int(r, "id"),
            "name": helpers.row_text(r, "name"),
            "role": helpers.row_text(r, "role"),
        }
        for r in conn.execute(
            "SELECT id, name, role FROM staff WHERE active = 1 ORDER BY id"
        ).fetchall()
        if helpers.row_int(r, "id") not in covered
    ]


cycle_detail: Callable[..., helpers.Record] = listing.detail_maker(
    "appraisal_cycles", _cycle_flags, id_name="cycle_id"
)


def add_cycle(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    period_start: object,
    period_end: object,
    due_on: object,
    note: str = "",
) -> helpers.Record:
    actor, code = helpers.actor_code(actor, code, 40)
    title = validation.require_text(title, "title")
    start = validation.parse_date(period_start, "period_start")
    end = validation.parse_date(period_end, "period_end")
    due = validation.parse_date(due_on, "due_on")
    if end <= start:
        raise ValidationError("period_end must be after period_start")
    if due < end:
        raise ValidationError("due_on must not precede period_end")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM appraisal_cycles WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"appraisal cycle {code} already exists")
        cycle_id = helpers.insert_audited(
            conn,
            actor,
            "appraisal_cycles",
            "appraisals.cycle_add",
            code=code,
            title=title,
            period_start=start,
            period_end=end,
            due_on=due,
            note=note,
            audit_detail=code,
        )
        return cycle_detail(conn, cycle_id)


def transition_cycle(
    store: Store, actor: str, cycle_id: int, *, to_status: str, note: str = ""
) -> helpers.Record:
    actor, to_status, note = helpers.actor_choice_note(
        actor, to_status, "status", CYCLE_STATUSES, note
    )
    with store.write() as conn:
        cycle = helpers.get_row(conn, "appraisal_cycles", cycle_id)
        current = helpers.row_text(cycle, "status")
        if to_status not in CYCLE_TRANSITIONS[current]:
            raise StateError(f"appraisal cycle {cycle_id} is {current}; cannot become {to_status}")
        if to_status == "closed":
            open_count = conn.execute(
                "SELECT COUNT(*) FROM appraisals WHERE cycle_id = ?"
                " AND status NOT IN ('completed', 'cancelled')",
                (cycle_id,),
            ).fetchone()[0]
            if open_count and not note:
                raise RuleError(
                    f"cycle still has {open_count} unfinished appraisal(s);"
                    " finish them or record a closure note"
                )
        helpers.update_audited(
            conn,
            actor,
            "appraisal_cycles",
            cycle_id,
            "appraisals.cycle_transition",
            status=to_status,
            note=note or helpers.row_text(cycle, "note"),
            audit_detail=to_status,
        )
        return cycle_detail(conn, cycle_id)


def schedule_appraisal(
    store: Store,
    actor: str,
    *,
    cycle_id: int,
    staff_id: int,
    reviewer_staff_id: int,
    note: str = "",
) -> helpers.Record:
    actor, note = helpers.actor_note(actor, note)
    if staff_id == reviewer_staff_id:
        raise RuleError("a staff member cannot review their own appraisal")
    with store.write() as conn:
        cycle = helpers.get_row(conn, "appraisal_cycles", cycle_id)
        if cycle["status"] == "closed":
            raise StateError(f"appraisal cycle {cycle_id} is closed")
        helpers.active_staff(conn, staff_id)
        reviewer = helpers.active_staff(conn, reviewer_staff_id)
        if helpers.row_text(reviewer, "role") not in REVIEWER_ROLES:
            raise RuleError("the reviewer must be a supervisor or coordinator")
        if conn.execute(
            "SELECT id FROM appraisals WHERE cycle_id = ? AND staff_id = ?", (cycle_id, staff_id)
        ).fetchone():
            raise RuleError(f"staff {staff_id} already has an appraisal in cycle {cycle_id}")
        appraisal_id = helpers.insert_audited(
            conn,
            actor,
            "appraisals",
            "appraisals.schedule",
            cycle_id=cycle_id,
            staff_id=staff_id,
            reviewer_staff_id=reviewer_staff_id,
            note=note,
            audit_detail=helpers.row_text(cycle, "code"),
        )
        return appraisal_detail(conn, appraisal_id)


def add_objective(
    store: Store,
    actor: str,
    *,
    appraisal_id: int,
    title: str,
    measure: str = "",
    weight_pct: int = 0,
) -> helpers.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    measure = validation.optional_text(measure, "measure")
    weight_pct = validation.require_int(weight_pct, "weight_pct", minimum=0, maximum=100)
    with store.write() as conn:
        appraisal = helpers.get_row(conn, "appraisals", appraisal_id)
        if appraisal["status"] in ("completed", "cancelled"):
            raise StateError(f"appraisal {appraisal_id} is {appraisal['status']}")
        total_value = conn.execute(
            "SELECT COALESCE(SUM(weight_pct), 0) FROM appraisal_objectives WHERE appraisal_id = ?",
            (appraisal_id,),
        ).fetchone()[0]
        if int(total_value) + weight_pct > 100:
            raise RuleError(
                f"objective weights would total {int(total_value) + weight_pct}%; the cap is 100%"
            )
        sort_order = conn.execute(
            "SELECT COUNT(*) FROM appraisal_objectives WHERE appraisal_id = ?", (appraisal_id,)
        ).fetchone()[0]
        helpers.insert_audited(
            conn,
            actor,
            "appraisal_objectives",
            "appraisals.objective_add",
            appraisal_id=appraisal_id,
            title=title,
            measure=measure,
            weight_pct=weight_pct,
            sort_order=int(sort_order),
        )
        return appraisal_detail(conn, appraisal_id)


def record_objective_outcome(
    store: Store, actor: str, objective_id: int, *, outcome: str, progress_note: str = ""
) -> helpers.Record:
    actor = helpers.require_actor(actor)
    outcome, progress_note = helpers.choice_note(
        outcome,
        "outcome",
        tuple(s for s in OBJECTIVE_STATUSES if s != "open"),
        progress_note,
        note_field="progress_note",
    )
    with store.write() as conn:
        objective = helpers.get_row(conn, "appraisal_objectives", objective_id)
        appraisal = helpers.get_row(conn, "appraisals", helpers.row_int(objective, "appraisal_id"))
        if appraisal["status"] in ("completed", "cancelled"):
            raise StateError(f"appraisal {appraisal['id']} is {appraisal['status']}")
        if objective["status"] != "open":
            raise StateError(f"objective {objective_id} is already {objective['status']}")
        helpers.update_audited(
            conn,
            actor,
            "appraisal_objectives",
            objective_id,
            "appraisals.objective_outcome",
            status=outcome,
            progress_note=progress_note,
            audit_detail=outcome,
        )
        return appraisal_detail(conn, helpers.row_int(objective, "appraisal_id"))


def submit_self_review(
    store: Store, actor: str, appraisal_id: int, *, on: object = None
) -> helpers.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    with store.write() as conn:
        appraisal = helpers.get_row(conn, "appraisals", appraisal_id)
        if appraisal["status"] != "scheduled":
            raise StateError(
                f"appraisal {appraisal_id} is {appraisal['status']}; self-review needs scheduled"
            )
        helpers.update_fields(
            conn, "appraisals", appraisal_id, status="self_review", self_review_on=day
        )
        return audited(
            conn, actor, "appraisals.self_review", "appraisals", appraisal_id, appraisal_detail
        )


def hold_appraisal(
    store: Store,
    actor: str,
    appraisal_id: int,
    *,
    rating: str,
    held_on: object = None,
    summary: str = "",
) -> helpers.Record:
    actor, rating, day = helpers.choice_day_inputs(
        actor, rating, RATINGS, held_on, "rating/held_on"
    )
    if day > validation.today():
        raise ValidationError("held_on must not be in the future")
    summary = validation.optional_text(summary, "summary")
    with store.write() as conn:
        appraisal = helpers.get_row(conn, "appraisals", appraisal_id)
        if appraisal["status"] not in ("scheduled", "self_review"):
            raise StateError(f"appraisal {appraisal_id} is {appraisal['status']}; cannot hold")
        helpers.update_fields(
            conn,
            "appraisals",
            appraisal_id,
            status="held",
            held_on=day,
            overall_rating=rating,
            summary=summary,
        )
        # Rating is a personnel record: audit carries no detail.
        return audited(conn, actor, "appraisals.hold", "appraisals", appraisal_id, appraisal_detail)


def complete_appraisal(store: Store, actor: str, appraisal_id: int) -> helpers.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        appraisal = helpers.get_row(conn, "appraisals", appraisal_id)
        if appraisal["status"] != "held":
            raise StateError(f"appraisal {appraisal_id} is {appraisal['status']}; hold it first")
        open_objectives = conn.execute(
            "SELECT COUNT(*) FROM appraisal_objectives WHERE appraisal_id = ? AND status = 'open'",
            (appraisal_id,),
        ).fetchone()[0]
        if open_objectives:
            raise RuleError(
                f"{open_objectives} objective(s) still open; record outcomes before completing"
            )
        helpers.update_fields(conn, "appraisals", appraisal_id, status="completed")
        return audited(
            conn, actor, "appraisals.complete", "appraisals", appraisal_id, appraisal_detail
        )


def _cancel_appraisal_body(
    conn: helpers.Conn, appraisal: helpers.Record, appraisal_id: int, reason: str
) -> tuple[helpers.Record, str]:
    if appraisal["status"] in ("completed", "cancelled"):
        raise StateError(f"appraisal {appraisal_id} is {appraisal['status']}")
    return {"status": "cancelled", "note": reason}, ""


cancel_appraisal = listing.cancel_maker(
    "appraisals", "appraisals.cancel", appraisal_detail, _cancel_appraisal_body, text_max=300
)


from .appraisals_report import (  # noqa: E402
    appraisals_report as appraisals_report,
    carry_over_objectives as carry_over_objectives,
    list_appraisals as list_appraisals,
    list_cycles as list_cycles,
)
