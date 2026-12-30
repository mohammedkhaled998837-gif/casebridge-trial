"""Volunteer training scheduling, completion and expiry listing."""

from datetime import date

from . import helpers, listing, validation
from .entries import OptText, Record
from .errors import StateError, ValidationError
from .store import Store


def schedule_training(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    kind: str,
    course: str,
    scheduled_on: object,
    trainer_id: int | None = None,
) -> Record:
    actor = helpers.require_actor(actor)
    kind = validation.require_choice(kind, "kind", validation.TRAINING_KINDS)
    course = validation.require_text(course, "course")
    scheduled = validation.parse_date(scheduled_on, "scheduled_on")
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] in ("exited", "rejected"):
            raise StateError(f"volunteer {volunteer_id} is {volunteer['status']}")
        helpers.check_ref(conn, "staff", trainer_id)
        duplicate = conn.execute(
            "SELECT id FROM volunteer_trainings WHERE volunteer_id = ?"
            " AND kind = ? AND course = ? AND status = 'scheduled'",
            (volunteer_id, kind, course),
        ).fetchone()
        if duplicate is not None:
            raise StateError(f"same training already scheduled (id {duplicate[0]})")
        cur = conn.execute(
            "INSERT INTO volunteer_trainings (volunteer_id, kind, course, scheduled_on,"
            " trainer_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                volunteer_id,
                kind,
                course,
                scheduled.isoformat(),
                trainer_id,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        training_id = helpers.last_id(cur)
        helpers.audit(conn, actor, "volunteer.training_schedule", "volunteers", volunteer_id, kind)
        return helpers.fetch_dict(conn, "volunteer_trainings", training_id)


def complete_training(
    store: Store,
    actor: str,
    training_id: int,
    *,
    completed_on: object,
    valid_months: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    completed = validation.parse_date(completed_on, "completed_on")
    note = validation.optional_text(note, "note")
    if valid_months is None:
        raise ValidationError(
            "valid_months is a clinic choice; training validity is never assumed to be forever"
        )
    valid_months = validation.require_int(valid_months, "valid_months", minimum=1, maximum=120)
    expires = None
    if valid_months is not None:
        month_index = completed.year * 12 + (completed.month - 1) + valid_months
        year, month = divmod(month_index, 12)
        # Clamp the day for shorter target months (Jan 31 + 1 month).
        day = min(
            completed.day,
            [
                31,
                29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28,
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
            ][month],
        )
        expires = date(year, month + 1, day).isoformat()
    with store.write() as conn:
        training = helpers.get_row(conn, "volunteer_trainings", training_id)
        volunteer = helpers.get_row(conn, "volunteers", int(training["volunteer_id"]))
        if volunteer["status"] in ("exited", "rejected"):
            raise StateError(f"volunteer is {volunteer['status']}; training completion refused")
        if training["status"] == "completed":
            raise StateError(f"training {training_id} is already completed")
        if training["scheduled_on"] and completed.isoformat() < training["scheduled_on"]:
            raise ValidationError("completed_on cannot be before scheduled_on")
        helpers.update_fields(
            conn,
            "volunteer_trainings",
            training_id,
            status="completed",
            completed_on=completed.isoformat(),
            expires_on=expires,
            note=note,
        )
        helpers.audit(
            conn,
            actor,
            "volunteer.training_complete",
            "volunteers",
            int(training["volunteer_id"]),
            training["kind"],
        )
        return helpers.fetch_dict(conn, "volunteer_trainings", training_id)


def record_training(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    kind: str,
    course: str,
    completed_on: object,
    valid_months: int | None = None,
    trainer_id: int | None = None,
) -> Record:
    """Schedule and immediately complete a training (external courses)."""
    completed = validation.parse_date(completed_on, "completed_on")
    scheduled = schedule_training(
        store,
        actor,
        volunteer_id,
        kind=kind,
        course=course,
        scheduled_on=completed,
        trainer_id=trainer_id,
    )
    return complete_training(
        store, actor, int(scheduled["id"]), completed_on=completed, valid_months=valid_months
    )


def list_trainings(
    store: Store,
    *,
    volunteer_id: int | None = None,
    status: OptText = None,
    expiring_before: object = None,
    as_of: object = None,
) -> list[Record]:
    rows = listing.row_list(
        store,
        "volunteer_trainings t JOIN volunteers v ON v.id = t.volunteer_id|t.expires_on, "
        "t.scheduled_on, t.id",
        "t.*, v.full_name, v.status AS volunteer_status",
        (
            ("day", as_of),
            ("parent", "t.volunteer_id", volunteer_id, "volunteers"),
            ("choice", "t.status", status, ("scheduled", "completed"), "status"),
            (
                "clause_date",
                "t.expires_on IS NOT NULL AND t.expires_on <= ?",
                expiring_before,
                "expiring_before",
            ),
        ),
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    for row in rows:
        row["expired"] = bool(
            row["status"] == "completed"
            and row["expires_on"]
            and date.fromisoformat(row["expires_on"]) < day
        )
    return rows


# --- supervision and hours -------------------------------------------
