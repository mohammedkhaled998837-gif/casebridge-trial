"""Volunteer recruitment, training, supervision and hours.

The pipeline is administrative: applicant -> screening -> training
-> active (paused/exited/rejected off-ramps). Activation is gated on
current induction, safeguarding and confidentiality training plus a
named supervisor, because volunteers may sit near confidential
intake work. Supervision sessions and logged hours give coordinators
an overdue list instead of relying on memory. Nothing here assesses
anyone's legal work; it tracks readiness and oversight records.
"""

from datetime import date, timedelta
from typing import Any

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, OptText, Record, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store

# Forward pipeline; paused may resume to active, exited/rejected are final.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "applicant": ("screening", "rejected", "exited"),
    "screening": ("training", "rejected", "exited"),
    "training": ("active", "paused", "rejected", "exited"),
    "active": ("paused", "exited"),
    "paused": ("active", "exited"),
    "exited": (),
    "rejected": (),
}


def _parse_skills(value: object) -> StrList:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, list):
        parts = list(value)
    else:
        raise ValidationError("skills must be a comma-separated list of issue areas")
    return sorted({validation.require_choice(p, "skill", validation.ISSUE_AREAS) for p in parts})


def _training_state(conn: Conn, volunteer_id: int, as_of: date) -> Record:
    """Current required-training posture as of a date."""
    rows = conn.execute(
        "SELECT * FROM volunteer_trainings WHERE volunteer_id = ? AND status = 'completed'"
        " ORDER BY completed_on, id",
        (volunteer_id,),
    ).fetchall()
    current: dict[str, Record] = {}
    expired: StrList = []
    for row in rows:
        if row["kind"] not in validation.REQUIRED_TRAINING:
            continue
        if row["completed_on"] and date.fromisoformat(row["completed_on"]) > as_of:
            continue  # future training is not ready yet
        expires = row["expires_on"]
        if expires is not None and date.fromisoformat(expires) >= as_of:
            current[row["kind"]] = helpers.row_dict(row)
        elif row["kind"] not in current:
            expired.append(row["kind"])
    missing = [k for k in validation.REQUIRED_TRAINING if k not in current]
    return {
        "required": list(validation.REQUIRED_TRAINING),
        "current": sorted(current),
        "missing": missing,
        "expired": sorted(set(expired) - set(current)),
        "ready": not missing,
        "earliest_expiry": min(
            (r["expires_on"] for r in current.values() if r["expires_on"]), default=None
        ),
    }


def volunteer_detail(conn: Conn, volunteer_id: int, *, as_of: date | None = None) -> Record:
    day = as_of or date.today()
    volunteer = helpers.row_dict(helpers.get_row(conn, "volunteers", volunteer_id))
    volunteer["language_list"] = volunteer["languages"].split(",") if volunteer["languages"] else []
    volunteer["skill_list"] = volunteer["skills"].split(",") if volunteer["skills"] else []
    volunteer["training"] = _training_state(conn, volunteer_id, day)
    last_sup = conn.execute(
        "SELECT * FROM volunteer_supervisions WHERE volunteer_id = ?"
        " ORDER BY held_on DESC, id DESC LIMIT 1",
        (volunteer_id,),
    ).fetchone()
    volunteer["last_supervision"] = helpers.row_dict(last_sup) if last_sup else None
    volunteer["supervision_due_on"] = last_sup["next_due_on"] if last_sup else None
    volunteer["supervision_overdue"] = bool(
        volunteer["status"] == "active"
        and last_sup
        and last_sup["next_due_on"]
        and date.fromisoformat(last_sup["next_due_on"]) < day
    )
    totals = conn.execute(
        "SELECT COUNT(*) AS entries, COALESCE(SUM(minutes), 0) AS minutes"
        " FROM volunteer_hours WHERE volunteer_id = ?",
        (volunteer_id,),
    ).fetchone()
    volunteer["hours_entries"] = int(totals["entries"])
    volunteer["total_minutes"] = int(totals["minutes"])
    volunteer["total_hours"] = round(int(totals["minutes"]) / 60, 2)
    return volunteer


def add_volunteer(
    store: Store,
    actor: str,
    *,
    full_name: str,
    applied_on: object,
    contact: str = "",
    languages: object = "",
    skills: object = "",
    source: str = "",
    supervisor_id: int | None = None,
    hours_per_week: int = 0,
    status: str = "applicant",
) -> Record:
    actor = helpers.require_actor(actor)
    status = validation.require_choice(status, "status", validation.VOLUNTEER_STATUSES)
    full_name = validation.require_text(full_name, "full_name")
    applied = validation.parse_date(applied_on, "applied_on")
    if applied > date.today():
        raise ValidationError("applied_on is in the future")
    contact = validation.require_contact(contact) if contact else ""
    source = validation.optional_text(source, "source", max_len=200)
    language_list = validation.parse_languages(languages) if languages not in ("", None, []) else []
    skill_list = _parse_skills(skills)
    hours_per_week = validation.require_int(hours_per_week, "hours_per_week", minimum=0, maximum=80)
    with store.write() as conn:
        if supervisor_id is not None:
            supervisor = helpers.get_row(conn, "staff", supervisor_id)
            if not supervisor["active"]:
                raise RuleError(f"supervisor {supervisor_id} is inactive")
        duplicate = conn.execute(
            "SELECT id, status FROM volunteers WHERE normalized_name = ?"
            " AND status NOT IN ('exited', 'rejected')",
            (validation.normalize_name(full_name),),
        ).fetchone()
        if duplicate:
            raise RuleError(
                f"volunteer '{full_name}' already in pipeline"
                f" (id {duplicate['id']}, {duplicate['status']})"
            )
        volunteer_id = helpers.insert_fields(
            conn,
            "volunteers",
            "full_name normalized_name contact languages skills source status "
            "applied_on supervisor_id hours_per_week",
            (
                full_name,
                validation.normalize_name(full_name),
                contact,
                ",".join(language_list),
                ",".join(skill_list),
                source,
                status,
                applied.isoformat(),
                supervisor_id,
                hours_per_week,
            ),
        )
        helpers.audit(conn, actor, "volunteer.add", "volunteers", volunteer_id, full_name)
        return volunteer_detail(conn, volunteer_id)


list_volunteers = listing.detail_lister(
    "volunteers|applied_on, id|status:str? skill:str? as_of:object",
    volunteer_detail,
    (
        "day;choice:status;csv_member:skills:skill",
        validation.VOLUNTEER_STATUSES,
        validation.ISSUE_AREAS,
    ),
)


def get_volunteer(store: Store, volunteer_id: int, *, as_of: object = None) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    return volunteer_detail(store.conn, volunteer_id, as_of=day)


def transition_volunteer(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    to_status: str,
    on: object,
    reason: str = "",
    supervisor_id: int | None = None,
) -> Record:
    """Move a volunteer along the pipeline, enforcing readiness gates."""
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "to_status", validation.VOLUNTEER_STATUSES)
    day = validation.parse_date(on, "on")
    reason = validation.optional_text(reason, "reason")
    if to_status in ("exited", "rejected") and not reason:
        raise ValidationError(f"reason is required when a volunteer is {to_status}")
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        current = volunteer["status"]
        helpers.check_transition(current, TRANSITIONS, to_status, f"volunteer {volunteer_id}")
        if day.isoformat() < volunteer["applied_on"]:
            raise ValidationError("transition date cannot be before applied_on")
        if volunteer["started_on"] and day.isoformat() < volunteer["started_on"]:
            raise ValidationError(
                f"transition date cannot be before started_on {volunteer['started_on']}"
            )
        # Transition order is guarded by applied_on/started_on above.
        new_supervisor = volunteer["supervisor_id"]
        if supervisor_id is not None:
            supervisor = helpers.get_row(conn, "staff", supervisor_id)
            if not supervisor["active"]:
                raise RuleError(f"supervisor {supervisor_id} is inactive")
            new_supervisor = supervisor_id
        if to_status == "active":
            if new_supervisor is None:
                raise RuleError("volunteer needs a named supervisor before activation")
            state = _training_state(conn, volunteer_id, day)
            if not state["ready"]:
                raise RuleError(
                    "required training incomplete or expired: " + ", ".join(state["missing"])
                )
        started = volunteer["started_on"]
        if to_status == "active" and started is None:
            started = day.isoformat()
        exited = day.isoformat() if to_status in ("exited", "rejected") else None
        helpers.update_fields(
            conn,
            "volunteers",
            volunteer_id,
            "status supervisor_id started_on exited_on exit_reason",
            (
                to_status,
                new_supervisor,
                started,
                exited,
                reason if exited else volunteer["exit_reason"],
            ),
        )
        return audited(
            conn,
            actor,
            "volunteer.transition",
            "volunteers",
            volunteer_id,
            volunteer_detail,
            f"{current}->{to_status}",
            as_of=day,
        )


def assign_supervisor(store: Store, actor: str, volunteer_id: int, *, supervisor_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] in ("exited", "rejected"):
            raise StateError(f"volunteer {volunteer_id} is {volunteer['status']}")
        supervisor = helpers.get_row(conn, "staff", supervisor_id)
        if not supervisor["active"]:
            raise RuleError(f"supervisor {supervisor_id} is inactive")
        helpers.update_fields(conn, "volunteers", volunteer_id, "supervisor_id", (supervisor_id,))
        helpers.audit(
            conn, actor, "volunteer.supervisor", "volunteers", volunteer_id, str(supervisor_id)
        )
        return volunteer_detail(conn, volunteer_id)


# --- training --------------------------------------------------------


def record_supervision(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    supervisor_id: int,
    held_on: object,
    outcome: str = "",
    next_due_on: object = None,
    interval_days: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    held = validation.parse_date(held_on, "held_on")
    if not outcome:
        raise ValidationError("outcome is a clinic record; state it, none is assumed")
    outcome = validation.require_choice(outcome, "outcome", validation.SUPERVISION_OUTCOMES)
    if held > date.today():
        raise ValidationError("held_on is in the future")
    note = validation.optional_text(note, "note")
    if next_due_on is not None and interval_days is not None:
        raise ValidationError("pass next_due_on or interval_days, not both")
    if interval_days is not None:
        interval_days = validation.require_int(
            interval_days, "interval_days", minimum=1, maximum=730
        )
        next_due = held + timedelta(days=interval_days)
    elif next_due_on is not None:
        next_due = validation.parse_date(next_due_on, "next_due_on")
        if next_due <= held:
            raise ValidationError("next_due_on must be after held_on")
    else:
        raise ValidationError("next_due_on or interval_days is a clinic choice; none is assumed")
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] in ("exited", "rejected", "applicant"):
            raise StateError(
                f"volunteer {volunteer_id} is {volunteer['status']}; supervision not applicable"
            )
        supervisor = helpers.get_row(conn, "staff", supervisor_id)
        if not supervisor["active"]:
            raise RuleError(f"supervisor {supervisor_id} is inactive")
        if (
            volunteer["supervisor_id"] is not None
            and int(volunteer["supervisor_id"]) != supervisor_id
            and supervisor["role"] != "supervisor"
        ):
            raise RuleError(
                "supervision must be by the named supervisor or a supervisor-role staff member"
            )
        if held.isoformat() < volunteer["applied_on"]:
            raise ValidationError("held_on cannot be before applied_on")
        cur = conn.execute(
            "INSERT INTO volunteer_supervisions (volunteer_id, supervisor_id, held_on,"
            " next_due_on, outcome, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                volunteer_id,
                supervisor_id,
                held.isoformat(),
                next_due.isoformat(),
                outcome,
                note,
                helpers.now_iso(),
            ),
        )
        supervision_id = helpers.last_id(cur)
        helpers.audit(conn, actor, "volunteer.supervision", "volunteers", volunteer_id, outcome)
        return helpers.row_dict(helpers.get_row(conn, "volunteer_supervisions", supervision_id))


def log_hours(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    worked_on: object,
    minutes: int,
    activity: str,
    programme_id: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    worked = validation.parse_date(worked_on, "worked_on")
    minutes = validation.require_int(minutes, "minutes", minimum=1, maximum=24 * 60)
    activity = validation.require_text(activity, "activity")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] not in ("training", "active", "paused"):
            raise StateError(
                f"volunteer {volunteer_id} is {volunteer['status']}; hours cannot be logged"
            )
        if worked.isoformat() < volunteer["applied_on"]:
            raise ValidationError("worked_on cannot be before applied_on")
        if worked > date.today():
            raise ValidationError("worked_on is in the future")
        duplicate = conn.execute(
            "SELECT id FROM volunteer_hours WHERE volunteer_id = ?"
            " AND worked_on = ? AND minutes = ? AND activity = ?",
            (volunteer_id, worked.isoformat(), minutes, activity),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(
                f"identical hours entry already logged (id {duplicate[0]}); duplicate refused"
            )
        if programme_id is not None:
            programme = helpers.get_row(conn, "programmes", programme_id)
            if not programme["active"]:
                raise RuleError(f"programme {programme_id} is inactive")
        same_day = helpers.sum_rows(
            conn,
            "minutes",
            "volunteer_hours WHERE volunteer_id = ? AND worked_on = ?",
            (volunteer_id, worked.isoformat()),
        )
        if same_day + minutes > 24 * 60:
            raise RuleError("logged minutes for one day cannot exceed 24 hours")
        cur = conn.execute(
            "INSERT INTO volunteer_hours (volunteer_id, worked_on, minutes, activity,"
            " programme_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                volunteer_id,
                worked.isoformat(),
                minutes,
                activity,
                programme_id,
                note,
                helpers.now_iso(),
            ),
        )
        hours_id = helpers.last_id(cur)
        helpers.audit(conn, actor, "volunteer.hours", "volunteers", volunteer_id, str(minutes))
        return helpers.row_dict(helpers.get_row(conn, "volunteer_hours", hours_id))


def update_volunteer(
    store: Store,
    actor: str,
    volunteer_id: int,
    *,
    contact: OptText = None,
    languages: object = None,
    skills: object = None,
    hours_per_week: int | None = None,
) -> Record:
    """Update contact details, languages, skills or availability."""
    actor = helpers.require_actor(actor)
    if contact is None and languages is None and skills is None and hours_per_week is None:
        raise ValidationError("nothing to update")
    with store.write() as conn:
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] in ("exited", "rejected"):
            raise StateError(f"volunteer {volunteer_id} is {volunteer['status']}")
        new_contact = (
            validation.optional_text(contact, "contact", max_len=300)
            if contact is not None
            else volunteer["contact"]
        )
        new_languages = (
            ",".join(validation.parse_languages(languages))
            if languages is not None
            else volunteer["languages"]
        )
        new_skills = ",".join(_parse_skills(skills)) if skills is not None else volunteer["skills"]
        new_hours = (
            validation.require_int(hours_per_week, "hours_per_week", minimum=0, maximum=80)
            if hours_per_week is not None
            else int(volunteer["hours_per_week"])
        )
        helpers.update_fields(
            conn,
            "volunteers",
            volunteer_id,
            "contact languages skills hours_per_week",
            (new_contact, new_languages, new_skills, new_hours),
        )
        helpers.audit(conn, actor, "volunteer.update", "volunteers", volunteer_id)
        return volunteer_detail(conn, volunteer_id)


def volunteer_report(store: Store, *, as_of: object = None, since: object = None) -> Record:
    """Delegate to volunteer_reports (kept for API compatibility)."""
    from .volunteer_reports import volunteer_report as _report

    return _report(store, as_of=as_of, since=since)


def coverage_report(store: Store, *, as_of: object = None) -> Record:
    """Delegate to volunteer_reports (kept for API compatibility)."""
    from .volunteer_reports import coverage_report as _report

    return _report(store, as_of=as_of)


def schedule_training(store: Store, actor: str, volunteer_id: int, **kwargs: Any) -> Record:
    from .volunteer_training import schedule_training as _fn

    return _fn(store, actor, volunteer_id, **kwargs)


def complete_training(store: Store, actor: str, training_id: int, **kwargs: Any) -> Record:
    from .volunteer_training import complete_training as _fn

    return _fn(store, actor, training_id, **kwargs)


def record_training(store: Store, actor: str, volunteer_id: int, **kwargs: Any) -> Record:
    from .volunteer_training import record_training as _fn

    return _fn(store, actor, volunteer_id, **kwargs)


def list_trainings(store: Store, **kwargs: Any) -> list[Record]:
    from .volunteer_training import list_trainings as _fn

    return _fn(store, **kwargs)
