"""Appointment reminder scheduling and attempt log.

Operations only. A reminder is scheduled against a live appointment
for that appointment's person, on a stated channel and consent
basis; it is never sent by this tool. Staff record each attempt:
delivered marks the reminder sent, undelivered attempts reaching
the clinic-chosen limit mark it failed, and only a sent reminder can be confirmed by the client.
Contact and message detail never export or appear in reports or
lists.
"""

from datetime import date

from . import helpers, listing, validation
from .entries import OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

CHANNELS = ("sms", "email", "phone", "letter", "in_person")
STATUSES = ("scheduled", "sent", "confirmed", "failed", "cancelled")
CONSENT_BASES = ("explicit", "legitimate_interest", "contract")
ATTEMPT_OUTCOMES = ("delivered", "failed", "no_answer", "wrong_contact")


def _attempt_count(store: Store, reminder_id: int) -> int:
    return helpers.row_count(store.conn, "reminder_attempts WHERE reminder_id = ?", (reminder_id,))


def add_reminder(
    store: Store,
    actor: str,
    *,
    appointment_id: int,
    scheduled_on: object,
    channel: str = "",
    language: str = "",
    consent_basis: str = "",
    contact_detail: str = "",
    message_detail: str = "",
    note: str = "",
) -> Record:
    if not channel or not language or not consent_basis:
        raise ValidationError(
            "channel, language and consent_basis are clinic choices; "
            "none is assumed - state each one"
        )
    actor, channel = helpers.actor_choice(actor, channel, "channel", CHANNELS)
    language = validation.require_language(language)
    consent_basis = validation.require_choice(consent_basis, "consent_basis", CONSENT_BASES)
    if channel in ("sms", "email", "phone", "letter") and not contact_detail.strip():
        raise ValidationError(f"contact_detail is required for a {channel} reminder")
    day, contact_detail = helpers.date_note(
        scheduled_on, "scheduled_on", contact_detail, "contact_detail", note_max_len=300
    )
    message_detail = validation.optional_text(message_detail, "message_detail")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        appointment = helpers.get_row(conn, "appointments", appointment_id)
        if appointment["status"] != "scheduled":
            raise StateError(
                f"appointment {appointment_id} is {appointment['status']}, not scheduled"
            )
        person = helpers.get_row(conn, "persons", appointment["person_id"])
        if language != person["language"]:
            raise ValidationError(
                f"reminder language {language} does not match the "
                f"person's language {person['language']}"
            )
        if channel == "email" and "@" not in contact_detail:
            raise ValidationError("email reminder needs an email contact_detail")
        appointment_day = str(appointment["starts_at"])[:10]
        if day.isoformat() > appointment_day:
            raise ValidationError("scheduled_on cannot be after the appointment day")
        duplicate = conn.execute(
            "SELECT id FROM appointment_reminders WHERE appointment_id = ? AND channel = ?"
            " AND scheduled_on = ? AND status IN ('scheduled', 'sent', 'confirmed')",
            (appointment_id, channel, day.isoformat()),
        ).fetchone()
        if duplicate:
            raise RuleError(
                f"a {channel} reminder for appointment {appointment_id} on"
                f" {day.isoformat()} already exists"
            )
        reminder_id = helpers.insert_fields(
            conn,
            "appointment_reminders",
            appointment_id=appointment_id,
            person_id=int(appointment["person_id"]),
            channel=channel,
            language=language,
            scheduled_on=day.isoformat(),
            consent_basis=consent_basis,
            contact_detail=contact_detail,
            message_detail=message_detail,
            note=note,
        )
        helpers.audit(conn, actor, "reminder.add", "appointment_reminders", reminder_id, channel)
        return helpers.row_dict(helpers.get_row(conn, "appointment_reminders", reminder_id))


def record_attempt(
    store: Store,
    actor: str,
    reminder_id: int,
    *,
    attempted_by_staff_id: int,
    outcome: str,
    attempted_on: object = None,
    detail: str = "",
    max_attempts: int,
) -> Record:
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts < 1:
        raise ValidationError("max_attempts is the clinic choice and must be at least 1")
    actor, outcome, day, detail = helpers.transition_inputs(
        actor, outcome, ATTEMPT_OUTCOMES, attempted_on, detail, "outcome/attempted_on/detail:500"
    )
    validation.require_not_future(day, "attempted_on")
    with store.write() as conn:
        reminder = helpers.get_row(conn, "appointment_reminders", reminder_id)
        if reminder["status"] != "scheduled":
            raise StateError(f"reminder {reminder_id} is {reminder['status']}, not scheduled")
        helpers.active_staff(conn, attempted_by_staff_id)
        if day.isoformat() < str(reminder["scheduled_on"]):
            raise ValidationError("attempted_on cannot be before scheduled_on")
        appointment = helpers.get_row(conn, "appointments", reminder["appointment_id"])
        if appointment["status"] != "scheduled":
            raise StateError(
                f"appointment {reminder['appointment_id']} is "
                f"{appointment['status']}; reminder attempts refused"
            )
        if day.isoformat() > str(appointment["starts_at"])[:10]:
            raise ValidationError("attempted_on cannot be after the appointment day")
        attempt_id = helpers.insert_fields(
            conn,
            "reminder_attempts",
            reminder_id=reminder_id,
            attempted_by_staff_id=attempted_by_staff_id,
            attempted_on=day.isoformat(),
            outcome=outcome,
            detail=detail,
        )
        attempts = helpers.row_count(
            conn, "reminder_attempts WHERE reminder_id = ?", (reminder_id,)
        )
        if outcome == "delivered":
            status, sent_on = "sent", day.isoformat()
        elif outcome == "wrong_contact" or attempts >= max_attempts:
            status, sent_on = "failed", None
        else:
            status, sent_on = "scheduled", None
        helpers.update_fields(
            conn, "appointment_reminders", reminder_id, status=status, sent_on=sent_on
        )
        helpers.audit(conn, actor, "reminder.attempt", "reminder_attempts", attempt_id, outcome)
        result = helpers.row_dict(helpers.get_row(conn, "reminder_attempts", attempt_id))
        result["reminder_status"] = status
        result["attempts"] = attempts
        return result


def confirm_reminder(
    store: Store, actor: str, reminder_id: int, *, confirmed_on: object = None
) -> Record:
    actor, day = helpers.actor_day(actor, confirmed_on, "confirmed_on")
    validation.require_not_future(day, "confirmed_on")
    with store.write() as conn:
        reminder = helpers.get_row(conn, "appointment_reminders", reminder_id)
        if reminder["status"] != "sent":
            raise StateError(f"reminder {reminder_id} is {reminder['status']}, not sent")
        if reminder["sent_on"] and day.isoformat() < str(reminder["sent_on"]):
            raise ValidationError("confirmed_on cannot be before sent_on")
        appointment = helpers.get_row(conn, "appointments", reminder["appointment_id"])
        if appointment["status"] != "scheduled":
            raise StateError(
                f"appointment {reminder['appointment_id']} is "
                f"{appointment['status']}; confirmation refused"
            )
        if day.isoformat() > str(appointment["starts_at"])[:10]:
            raise ValidationError("confirmed_on cannot be after the appointment day")
        helpers.update_fields(
            conn,
            "appointment_reminders",
            reminder_id,
            status="confirmed",
            confirmed_on=day.isoformat(),
        )
        helpers.audit(conn, actor, "reminder.confirm", "appointment_reminders", reminder_id, "")
        return helpers.row_dict(helpers.get_row(conn, "appointment_reminders", reminder_id))


def cancel_reminder(store: Store, actor: str, reminder_id: int, *, note: str) -> Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        reminder = helpers.get_row(conn, "appointment_reminders", reminder_id)
        if reminder["status"] not in ("scheduled", "sent"):
            raise StateError(f"reminder {reminder_id} is {reminder['status']}")
        helpers.update_fields(
            conn, "appointment_reminders", reminder_id, status="cancelled", note=note
        )
        helpers.audit(conn, actor, "reminder.cancel", "appointment_reminders", reminder_id, "")
        return helpers.row_dict(helpers.get_row(conn, "appointment_reminders", reminder_id))


def list_reminders(
    store: Store,
    *,
    status: OptText = None,
    channel: OptText = None,
    appointment_id: int | None = None,
) -> list[Record]:
    result = listing.row_list(
        store,
        "appointment_reminders|scheduled_on, id",
        "id, appointment_id, person_id, channel, language, "
        "scheduled_on, status, consent_basis, sent_on, confirmed_on",
        (
            ("choice", "status", status, STATUSES),
            ("choice", "channel", channel, CHANNELS),
            ("parent", "appointment_id", appointment_id, "appointments"),
        ),
    )
    for entry in result:
        entry["attempts"] = _attempt_count(store, int(entry["id"]))
    return result


list_attempts = listing.row_lister(
    "reminder_attempts|attempted_on, id|reminder_id:int!",
    "id, reminder_id, attempted_by_staff_id, attempted_on, outcome",
    "parent_only:appointment_reminders:reminder_id;eq:reminder_id",
)


def _reminders_report_body(store: Store, day: date) -> Record:
    entries = list_reminders(store)
    overdue = [
        e
        for e in entries
        if e["status"] == "scheduled" and str(e["scheduled_on"]) < day.isoformat()
    ]
    due_today = [
        e
        for e in entries
        if e["status"] == "scheduled" and str(e["scheduled_on"]) == day.isoformat()
    ]
    unconfirmed = [e for e in entries if e["status"] == "sent"]
    failed = [e for e in entries if e["status"] == "failed"]
    by_channel: dict[str, Record] = {}
    for channel in CHANNELS:
        subset = [e for e in entries if e["channel"] == channel]
        if not subset:
            continue
        delivered = sum(1 for e in subset if e["status"] in ("sent", "confirmed"))
        attempted = sum(1 for e in subset if int(e["attempts"]) > 0)
        by_channel[channel] = {
            "reminders": len(subset),
            "attempted": attempted,
            "delivered": delivered,
            "delivery_rate": round(delivered / attempted, 4) if attempted else None,
        }
    return {
        "as_of": day.isoformat(),
        "overdue": overdue,
        "due_today": due_today,
        "unconfirmed": unconfirmed,
        "failed": failed,
        "by_channel": by_channel,
        "totals": {
            "reminders": len(entries),
            "scheduled": sum(1 for e in entries if e["status"] == "scheduled"),
            "sent": sum(1 for e in entries if e["status"] == "sent"),
            "confirmed": sum(1 for e in entries if e["status"] == "confirmed"),
            "failed": len(failed),
            "overdue": len(overdue),
        },
    }


reminders_report = listing.report_maker(_reminders_report_body)
