"""Appointments (with interpreter matching) and referrals."""

from datetime import datetime

from . import entries, helpers, history, listing, validation
from .audit_tail import audit_row
from .errors import ConflictError, RuleError, StateError, ValidationError
from .store import Store


def _overlaps(
    conn: entries.Conn, column: str, value: int, starts: datetime, ends: datetime
) -> list[int]:
    # column is one of a fixed set chosen by this module, never user input.
    if column not in ("staff_id", "interpreter_id", "person_id"):
        raise ValidationError(f"unknown overlap column: {column}")
    rows = conn.execute(
        f"SELECT id, starts_at, ends_at FROM appointments"
        f" WHERE {column} = ? AND status = 'scheduled'",
        (value,),
    ).fetchall()
    clash = []
    for row in rows:
        other_start = datetime.fromisoformat(row["starts_at"])
        other_end = datetime.fromisoformat(row["ends_at"])
        if starts < other_end and other_start < ends:
            clash.append(int(row["id"]))
    # Clinic sessions occupy staff, interpreters and booked clients too.
    session_sql = {
        "staff_id": (
            "SELECT s.id, s.starts_at, s.ends_at FROM session_staff ss"
            " JOIN clinic_sessions s ON s.id = ss.session_id"
            " WHERE ss.staff_id = ? AND s.status = 'scheduled'"
        ),
        "interpreter_id": (
            "SELECT s.id, s.starts_at, s.ends_at FROM session_interpreters si"
            " JOIN clinic_sessions s ON s.id = si.session_id"
            " WHERE si.interpreter_id = ? AND s.status = 'scheduled'"
        ),
        "person_id": (
            "SELECT s.id, s.starts_at, s.ends_at FROM session_bookings b"
            " JOIN clinic_sessions s ON s.id = b.session_id"
            " WHERE b.person_id = ? AND b.status = 'booked' AND s.status = 'scheduled'"
        ),
    }[column]
    for row in conn.execute(session_sql, (value,)):
        other_start = datetime.fromisoformat(row["starts_at"])
        other_end = datetime.fromisoformat(row["ends_at"])
        if starts < other_end and other_start < ends:
            clash.append(int(row["id"]))
    return clash


def book_appointment(
    store: Store,
    actor: str,
    *,
    person_id: int,
    staff_id: int,
    starts_at: object,
    ends_at: object,
    purpose: str,
    max_appointment_hours: int,
    mode: str = "in_person",
    location: str = "",
    matter_id: int | None = None,
    intake_id: int | None = None,
    interpreter_id: int | None = None,
) -> entries.Record:
    """Book only if staff, client and interpreter are all free.

    When the client's language differs from every language the staff
    member speaks, an interpreter covering the client's language (and
    the appointment mode) is required, not optional.
    """
    actor = helpers.require_actor(actor)
    purpose = validation.require_text(purpose, "purpose", max_len=1000)
    mode = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    location = validation.optional_text(location, "location", max_len=300)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    if (
        isinstance(max_appointment_hours, bool)
        or not isinstance(max_appointment_hours, int)
        or max_appointment_hours < 1
    ):
        raise ValidationError(
            "max_appointment_hours must be the clinic's own positive whole-hour limit"
        )
    if (ends - starts).total_seconds() > max_appointment_hours * 3600:
        raise ValidationError(
            f"appointment exceeds the clinic limit max_appointment_hours={max_appointment_hours}"
        )
    if matter_id is None and intake_id is None:
        raise ValidationError("an appointment needs a matter_id or an intake_id")
    with store.write() as conn:
        person = helpers.get_row(conn, "persons", person_id)
        staff = helpers.get_row(conn, "staff", staff_id)
        if not staff["active"]:
            raise RuleError(f"staff {staff_id} is inactive")
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if matter["status"] == "closed":
                raise StateError(f"matter {matter_id} is closed; cannot book appointments")
            if starts.date().isoformat() < matter["opened_on"]:
                raise ValidationError(
                    f"starts_at {starts.date()} is before the matter "
                    f"opened {matter['opened_on']}; check the date"
                )
            if matter["person_id"] != person_id:
                raise RuleError("appointment person does not match the matter's client")
        if intake_id is not None:
            intake = helpers.get_row(conn, "intakes", intake_id)
            if intake["person_id"] != person_id:
                raise RuleError("appointment person does not match the intake's applicant")
        staff_languages = staff["languages"].split(",")
        needs_interpreter = person["language"] not in staff_languages
        if needs_interpreter and interpreter_id is None:
            raise RuleError(
                f"client language '{person['language']}' is not spoken by staff"
                f" {staff_id}; an interpreter is required"
            )
        if interpreter_id is not None:
            interpreter = helpers.get_row(conn, "interpreters", interpreter_id)
            if not interpreter["active"]:
                raise RuleError(f"interpreter {interpreter_id} is inactive")
            if person["language"] not in interpreter["languages"].split(","):
                raise RuleError(
                    f"interpreter {interpreter_id} does not cover '{person['language']}'"
                )
            if mode not in interpreter["modes"].split(","):
                raise RuleError(f"interpreter {interpreter_id} does not work by {mode}")
        for column, value, label in (
            ("staff_id", staff_id, "staff"),
            ("person_id", person_id, "client"),
            ("interpreter_id", interpreter_id, "interpreter"),
        ):
            if value is None:
                continue
            clash = _overlaps(conn, column, value, starts, ends)
            if clash:
                raise ConflictError(
                    f"{label} already has scheduled appointment(s) {clash} overlapping"
                    f" {starts.isoformat()} to {ends.isoformat()}"
                )
        appointment_id = helpers.insert_created(
            conn,
            "appointments",
            matter_id=matter_id,
            intake_id=intake_id,
            person_id=person_id,
            staff_id=staff_id,
            interpreter_id=interpreter_id,
            starts_at=starts.isoformat(),
            ends_at=ends.isoformat(),
            mode=mode,
            location=location,
            purpose=purpose,
        )
        return audit_row(conn, actor, "appointment.book", "appointments", appointment_id, purpose)


list_appointments = listing.row_lister(
    "appointments|starts_at, id|staff_id:int? matter_id:int? status:str?",
    "*",
    "eq:staff_id;eq:matter_id;eq:status",
)


def resolve_appointment(
    store: Store, actor: str, appointment_id: int, *, outcome: str
) -> entries.Record:
    actor = helpers.require_actor(actor)
    outcome = validation.require_choice(outcome, "outcome", ("completed", "no_show", "cancelled"))
    with store.write() as conn:
        appointment = helpers.get_row(conn, "appointments", appointment_id)
        if appointment["status"] != "scheduled":
            raise StateError(f"appointment {appointment_id} is already {appointment['status']}")
        if outcome in ("completed", "no_show"):
            validation.require_moment_not_future(
                datetime.fromisoformat(appointment["starts_at"]), "starts_at"
            )
        history.remember(conn, "appointments", appointment)
        conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (outcome, appointment_id))
        if outcome == "cancelled":
            conn.execute(
                "UPDATE appointment_reminders SET status = 'cancelled',"
                " note = 'appointment cancelled'"
                " WHERE appointment_id = ? AND status IN ('scheduled','sent')",
                (appointment_id,),
            )
        return audit_row(
            conn, actor, "appointment.resolve", "appointments", appointment_id, outcome
        )


# --- referrals -------------------------------------------------------

REFERRAL_TRANSITIONS = helpers.transitions(
    "sent>accepted,declined,completed;accepted>completed,declined;declined>;completed>"
)


def add_referral(
    store: Store,
    actor: str,
    *,
    organisation: str,
    reason: str,
    sent_on: object,
    intake_id: int | None = None,
    matter_id: int | None = None,
    follow_up_on: object = None,
    partner_id: int | None = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    organisation = (
        validation.require_text(organisation, "organisation")
        if partner_id is None
        else organisation.strip()
    )
    reason = validation.require_text(reason, "reason", max_len=1000)
    sent = validation.require_not_future(validation.parse_date(sent_on, "sent_on"), "sent_on")
    follow = (
        validation.parse_date(follow_up_on, "follow_up_on") if follow_up_on is not None else None
    )
    if follow is not None and follow < sent:
        raise ValidationError("follow_up_on cannot be before sent_on")
    if intake_id is None and matter_id is None:
        raise ValidationError("a referral needs an intake_id or a matter_id")
    with store.write() as conn:
        issue_area: entries.OptText = None
        if intake_id is not None:
            intake = helpers.get_row(conn, "intakes", intake_id)
            issue_area = intake["issue_area"]
            if intake["status"] == "accepted" and matter_id is None:
                raise RuleError("intake is accepted; refer from its matter instead")
        if matter_id is not None:
            issue_area = helpers.get_row(conn, "matters", matter_id)["issue_area"]
        if partner_id is not None:
            from .partners import check_partner_for_referral

            partner = check_partner_for_referral(conn, partner_id, issue_area)
            if organisation and organisation != partner["organisation"]:
                raise RuleError(
                    "organisation does not match the partner record;"
                    " omit it or use the partner name"
                )
            organisation = partner["organisation"]
        duplicate = conn.execute(
            "SELECT id, organisation FROM referrals WHERE"
            " status IN ('sent','accepted') AND"
            " ((intake_id IS NOT NULL AND intake_id = ?)"
            "  OR (matter_id IS NOT NULL AND matter_id = ?))",
            (intake_id, matter_id),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(
                f"an open referral already exists (referral "
                f"{duplicate[0]} to {duplicate[1]}); close it before "
                "referring again"
            )
        referral_id = helpers.insert_created(
            conn,
            "referrals",
            intake_id=intake_id,
            matter_id=matter_id,
            organisation=organisation,
            reason=reason,
            status="sent",
            sent_on=sent.isoformat(),
            follow_up_on=entries.iso_or_none(follow),
            partner_id=partner_id,
        )
        if intake_id is not None:
            history.remember(conn, "intakes", helpers.get_row(conn, "intakes", intake_id), sent)
            conn.execute(
                "UPDATE intakes SET status = 'referred', updated_at = ?"
                " WHERE id = ? AND status IN ('new', 'screening', 'conflict_pending')",
                (helpers.now_iso(), intake_id),
            )
        return audit_row(conn, actor, "referral.add", "referrals", referral_id, organisation)


list_referrals = listing.row_lister("referrals|sent_on, id|status:str?", "*", "eq:status")


def update_referral(
    store: Store, actor: str, referral_id: int, *, status: str, outcome: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    outcome = validation.optional_text(outcome, "outcome")
    with store.write() as conn:
        referral = helpers.get_row(conn, "referrals", referral_id)
        allowed = REFERRAL_TRANSITIONS.get(referral["status"], ())
        if status not in allowed:
            raise StateError(
                f"referral {referral_id} is {referral['status']}; cannot move to {status}"
            )
        if status in ("declined", "completed") and not outcome:
            raise RuleError(f"a {status} referral requires an outcome note")
        history.remember(conn, "referrals", referral)
        conn.execute(
            "UPDATE referrals SET status = ?, outcome = ? WHERE id = ?",
            (status, outcome, referral_id),
        )
        if status == "declined" and referral["intake_id"] is not None:
            # Partner declined: intake returns to the clinic queue.
            history.remember(
                conn, "intakes", helpers.get_row(conn, "intakes", referral["intake_id"])
            )
            conn.execute(
                "UPDATE intakes SET status = 'screening', updated_at = ?"
                " WHERE id = ? AND status = 'referred'",
                (helpers.now_iso(), referral["intake_id"]),
            )
        return audit_row(conn, actor, "referral.update", "referrals", referral_id, status)
