"""Community legal education: modules, sessions, registrations.

Sessions deliver general legal information to a community audience.
They are not individual advice: registrations record attendance and
self-reported confidence, never a person's case. Modules carry a
review date so out-of-date material cannot be confirmed for delivery
without a fresh review. Capacity is enforced with a waitlist that
promotes in registration order when a place frees.
"""

from datetime import date, datetime, timedelta
from typing import Any

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import ConflictError, RuleError, StateError
from .store import Store

AUDIENCES = tuple("general_public tenants parents workers newcomers young_people other".split())
MODULE_STATUSES = ("draft", "active", "retired")
SESSION_STATUSES = ("planned", "confirmed", "delivered", "cancelled")


def create_module(
    store: Store,
    actor: str,
    *,
    title: object,
    topic: object = "other",
    audience: object = "general_public",
    learning_outcomes: object = "",
    materials_ref: object = "",
    version: object = "1",
    review_due_on: object = None,
) -> entries.Record:
    actor, name = helpers.actor_text(actor, title, "title", 200)
    topic_v = validation.require_choice(topic, "topic", validation.ISSUE_AREAS)
    audience_v = validation.require_choice(audience, "audience", AUDIENCES)
    outcomes = validation.optional_text(learning_outcomes, "learning_outcomes")
    materials = validation.optional_text(materials_ref, "materials_ref", max_len=300)
    version_v = validation.require_text(version, "version", max_len=30)
    due = (
        validation.parse_date(review_due_on, "review_due_on") if review_due_on is not None else None
    )
    with store.write() as conn:
        clash = conn.execute(
            "SELECT id FROM education_modules WHERE title = ? AND version = ?", (name, version_v)
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"education module '{name}' version {version_v} already exists")
        return helpers.insert_row(
            conn,
            actor,
            "education_modules",
            "education.module_created",
            title=name,
            topic=topic_v,
            audience=audience_v,
            learning_outcomes=outcomes,
            materials_ref=materials,
            version=version_v,
            review_due_on=entries.iso_or_none(due),
        )


def transition_module(
    store: Store, actor: str, module_id: object, *, to_status: object, on: object = None
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(
        actor, to_status, MODULE_STATUSES, on, "status/on"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        row = helpers.get_row(conn, "education_modules", module_id)
        allowed = helpers.transitions("draft>active,retired;active>retired;retired>")
        helpers.check_transition(row["status"], allowed, status, "education module")
        if status == "active":
            if not row["learning_outcomes"]:
                raise RuleError("activating a module requires recorded learning outcomes")
            if not row["review_due_on"]:
                raise RuleError("activating a module requires a review due date")
        helpers.update_fields(
            conn,
            "education_modules",
            module_id,
            status=status,
            reviewed_on=day.isoformat() if status == "active" else row["reviewed_on"],
        )
        return audit_row(
            conn, actor, "education.module_transition", "education_modules", module_id, status
        )


def review_module(
    store: Store, actor: str, module_id: object, *, review_due_on: object, on: object = None
) -> entries.Record:
    actor, due = helpers.actor_date(actor, review_due_on, "review_due_on")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    helpers.require_order(
        due, day, "next review due date must be after the review date", strict=True, error=RuleError
    )
    with store.write() as conn:
        row = helpers.get_row(conn, "education_modules", module_id)
        helpers.require_status(
            row, "!retired", StateError, "a retired module cannot be reviewed back into use"
        )
        helpers.update_fields(
            conn,
            "education_modules",
            module_id,
            reviewed_on=day.isoformat(),
            review_due_on=due.isoformat(),
        )
        return audit_row(conn, actor, "education.module_reviewed", "education_modules", module_id)


list_modules = listing.row_lister(
    "education_modules|id|status:object", "*", ("choice:status", MODULE_STATUSES)
)


def _check_facilitator_clash(conn: Any, facilitator_id: object, starts: str, ends: str) -> None:
    if facilitator_id is None:
        return
    clash = helpers.overlapping_rows(
        conn.execute(
            "SELECT id, starts_at, ends_at FROM education_sessions"
            " WHERE facilitator_staff_id = ? AND status IN ('planned', 'confirmed')",
            (facilitator_id,),
        ).fetchall(),
        datetime.fromisoformat(starts),
        datetime.fromisoformat(ends),
    )
    if clash:
        raise ConflictError(f"facilitator already leads education session {clash[0]['id']} then")


def create_session(
    store: Store,
    actor: str,
    *,
    title: object,
    starts_at: object,
    ends_at: object,
    module_id: object = None,
    topic: object = "other",
    audience: object = "general_public",
    language: object = "en",
    mode: object = "in_person",
    location_id: object = None,
    location_text: object = "",
    facilitator_staff_id: object = None,
    partner_id: object = None,
    capacity: object = 20,
    series_key: object = "",
    accessibility_notes: object = "",
) -> entries.Record:
    actor, name = helpers.actor_text(actor, title, "title", 200)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    helpers.require_order(
        ends, starts, "session ends_at must be after starts_at", strict=True, error=RuleError
    )
    topic_v = validation.require_choice(topic, "topic", validation.ISSUE_AREAS)
    audience_v = validation.require_choice(audience, "audience", AUDIENCES)
    language_v = validation.require_language(language)
    mode_v = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    capacity_v = validation.require_int(capacity, "capacity", minimum=1, maximum=1000)
    location_v = validation.optional_text(location_text, "location_text", max_len=300)
    series_v = validation.optional_text(series_key, "series_key", max_len=100)
    access_v = validation.optional_text(accessibility_notes, "accessibility_notes", max_len=500)
    with store.write() as conn:
        if module_id is not None:
            module = helpers.get_row(conn, "education_modules", module_id)
            helpers.require_status(
                module, "!retired", RuleError, "cannot schedule a session from a retired module"
            )
            topic_v = str(module["topic"])
        helpers.check_ref(conn, "outreach_locations", location_id)
        if facilitator_staff_id is not None:
            helpers.active_staff(conn, facilitator_staff_id, "facilitator")
        if partner_id is not None:
            partner = helpers.get_row(conn, "partners", partner_id)
            if not partner["active"]:
                raise RuleError("partner is not active")
        _check_facilitator_clash(conn, facilitator_staff_id, starts.isoformat(), ends.isoformat())
        return helpers.insert_row(
            conn,
            actor,
            "education_sessions",
            "education.session_created",
            title=name,
            module_id=module_id,
            topic=topic_v,
            audience=audience_v,
            language=language_v,
            mode=mode_v,
            location_id=location_id,
            location_text=location_v,
            facilitator_staff_id=facilitator_staff_id,
            partner_id=partner_id,
            starts_at=starts.isoformat(),
            ends_at=ends.isoformat(),
            capacity=capacity_v,
            series_key=series_v,
            accessibility_notes=access_v,
        )


def create_series(
    store: Store,
    actor: str,
    *,
    title: object,
    first_starts_at: object,
    duration_minutes: object,
    occurrences: object,
    interval_days: object = 7,
    **session_kwargs: Any,
) -> entries.Record:
    """Create a recurring series; clashes abort the whole series."""
    actor, name = helpers.actor_text(actor, title, "title", 200)
    first = validation.parse_datetime(first_starts_at, "first_starts_at")
    duration = validation.require_int(duration_minutes, "duration_minutes", minimum=15, maximum=720)
    count = validation.require_int(occurrences, "occurrences", minimum=2, maximum=52)
    interval = validation.require_int(interval_days, "interval_days", minimum=1, maximum=90)
    series_key = f"{name.lower().replace(' ', '-')}-{first.date().isoformat()}"
    created: list[entries.Record] = []
    with store.write():
        for index in range(count):
            starts = first + timedelta(days=interval * index)
            ends = starts + timedelta(minutes=duration)
            created.append(
                create_session(
                    store,
                    actor,
                    title=name,
                    starts_at=starts.isoformat(),
                    ends_at=ends.isoformat(),
                    series_key=series_key,
                    **session_kwargs,
                )
            )
    return {"series_key": series_key, "sessions": created, "count": len(created)}


def transition_session(
    store: Store,
    actor: str,
    session_id: object,
    *,
    to_status: object,
    on: object = None,
    actual_attendance: object = None,
    cancel_reason: object = "",
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(
        actor, to_status, SESSION_STATUSES, on, "status/on"
    )
    validation.require_not_future(day, "on")
    attendance = (
        validation.require_int(actual_attendance, "actual_attendance", minimum=0, maximum=100000)
        if actual_attendance is not None
        else None
    )
    reason = validation.optional_text(cancel_reason, "cancel_reason", max_len=500)
    with store.write() as conn:
        row = helpers.get_row(conn, "education_sessions", session_id)
        allowed = helpers.transitions(
            "planned>confirmed,cancelled;confirmed>delivered,cancelled;delivered>;cancelled>"
        )
        helpers.check_transition(row["status"], allowed, status, "education session")
        if status == "confirmed":
            if row["facilitator_staff_id"] is None:
                raise RuleError("confirming a session requires a named facilitator")
            if row["module_id"] is not None:
                module = helpers.get_row(conn, "education_modules", row["module_id"])
                helpers.require_status(
                    module, "active", RuleError, "session module must be active before confirmation"
                )
                session_day = str(row["starts_at"])[:10]
                if module["review_due_on"] and str(module["review_due_on"]) < session_day:
                    raise RuleError(
                        "module review falls due before this session; review the material first"
                    )
        if status == "cancelled" and not reason:
            raise RuleError("cancelling a session requires a reason")
        if status == "delivered" and attendance is None:
            attended = helpers.row_count(
                conn,
                "education_registrations WHERE session_id = ? AND status = 'attended'",
                (session_id,),
            )
            attendance = attended
        helpers.update_fields(
            conn,
            "education_sessions",
            session_id,
            status=status,
            delivered_on=day.isoformat() if status == "delivered" else row["delivered_on"],
            actual_attendance=attendance if status == "delivered" else row["actual_attendance"],
            cancel_reason=reason if status == "cancelled" else row["cancel_reason"],
        )
        if status == "cancelled":
            conn.execute(
                "UPDATE education_registrations SET status = 'cancelled', updated_at = ?"
                " WHERE session_id = ? AND status IN ('registered', 'waitlisted')",
                (helpers.now_iso(), session_id),
            )
        return audit_row(
            conn, actor, "education.session_transition", "education_sessions", session_id, status
        )


list_sessions = listing.row_lister(
    "education_sessions s LEFT JOIN education_modules m ON m.id = s.module_id|s.starts_at, s.id|"
    "status:object topic:object",
    "s.*, m.title AS module_title, (SELECT COUNT(*) FROM education_registrations r "
    "WHERE r.session_id = s.id AND r.status IN ('registered', 'attended')) AS booked, "
    "(SELECT COUNT(*) FROM education_registrations r WHERE r.session_id = s.id "
    "AND r.status = 'waitlisted') AS waitlisted",
    ("choice:s.status:status;choice:s.topic:topic", SESSION_STATUSES, validation.ISSUE_AREAS),
)


# Registrations/report live in education_registrations (500-line seam).

from .education_registrations import (  # noqa: E402, I001
    REGISTRATION_STATUSES as REGISTRATION_STATUSES,
    education_report as education_report,
    list_registrations as list_registrations,
    register as register,
    resolve_registration as resolve_registration,
)
