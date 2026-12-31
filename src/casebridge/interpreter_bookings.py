"""External interpreter agency bookings.

Operations only. The internal interpreter panel cannot cover every
language, dialect or hour, so the clinic buys interpreting from
agencies. An agency declares the languages and modes it covers and
its hourly rate; a booking is requested, then confirmed only when
the agency names the interpreter and gives a confirmation reference,
then completed, cancelled or recorded as a no-show. The same named
interpreter cannot be double-booked. Cost is estimated from the
agency rate at request time and can be corrected on completion to
the invoiced amount. Agency contacts, interpreter names and
confirmation references never export as a CSV register, never appear
in report entries, and never enter audit details. Nothing here
assesses interpreting quality; that stays with interpreter QA.
"""

from datetime import datetime, timedelta, timezone

from . import helpers, history, listing, validation
from .entries import Conn, Record, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store

AGENCY_STATUSES = ("active", "suspended", "closed")
BOOKING_STATUSES = ("requested", "confirmed", "completed", "cancelled", "no_show")


def _parse_modes(value: object) -> StrList:
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, list):
        parts = list(value)
    else:
        raise ValidationError("modes must be a comma-separated list")
    validation.require_present(parts, "modes must name at least one mode")
    return sorted(
        {validation.require_choice(p, "mode", validation.APPOINTMENT_MODES) for p in parts}
    )


def agency_detail(conn: Conn, agency_id: int) -> Record:
    agency = helpers.row_dict(helpers.get_row(conn, "interpreter_agencies", agency_id))
    agency.update(
        language_list=[p for p in str(agency["languages"]).split(",") if p],
        mode_list=[p for p in str(agency["modes"]).split(",") if p],
        booking_counts=helpers.group_counts(
            conn,
            "status",
            "agency_interpreter_bookings WHERE agency_id = ?",
            (agency_id,),
            defaults=BOOKING_STATUSES,
        ),
    )
    return agency


def add_agency(
    store: Store,
    actor: str,
    *,
    code: str,
    name: str,
    languages: object,
    modes: object = "in_person,phone,video",
    contact: str = "",
    hourly_rate_cents: int = 0,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    name = validation.require_text(name, "name")
    language_list = validation.parse_languages(languages)
    mode_list = _parse_modes(modes)
    contact = validation.optional_text(contact, "contact")
    hourly_rate_cents = validation.require_int(
        hourly_rate_cents, "hourly_rate_cents", 0, 10_000_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM interpreter_agencies WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"interpreter agency {code} already exists")
        agency_id = helpers.insert_audited(
            conn,
            actor,
            "interpreter_agencies",
            "agency.add",
            "code name contact languages modes hourly_rate_cents note",
            (
                code,
                name,
                contact,
                ",".join(language_list),
                ",".join(mode_list),
                hourly_rate_cents,
                note,
            ),
        )
        return agency_detail(conn, agency_id)


def transition_agency(
    store: Store, actor: str, agency_id: int, *, to_status: str, note: str = ""
) -> Record:
    actor, to_status, note = helpers.actor_choice_note(
        actor, to_status, "to_status", AGENCY_STATUSES, note
    )
    with store.write() as conn:
        agency = agency_detail(conn, agency_id)
        if agency["status"] == to_status:
            raise StateError(f"interpreter agency {agency_id} is already {to_status}")
        if to_status in ("suspended", "closed"):
            live = agency["booking_counts"]["requested"] + agency["booking_counts"]["confirmed"]
            if live:
                raise RuleError(
                    f"agency {agency['code']} still has {live} live booking(s); resolve them first"
                )
        helpers.update_audited(
            conn,
            actor,
            "interpreter_agencies",
            agency_id,
            "agency.transition",
            "status note",
            (to_status, note or str(agency["note"])),
            audit_detail=to_status,
        )
        return agency_detail(conn, agency_id)


def _booking_flags(conn: Conn, booking: Record, moment: datetime, booking_id: int) -> None:
    history.restore(conn, "agency_interpreter_bookings", booking, moment)
    agency = helpers.get_row(conn, "interpreter_agencies", int(booking["agency_id"]))
    booking["agency_code"] = str(agency["code"])
    starts = datetime.fromisoformat(str(booking["starts_at"]))
    ends = datetime.fromisoformat(str(booking["ends_at"]))
    booking.update(
        duration_minutes=int((ends - starts).total_seconds() // 60),
        unconfirmed_soon=bool(
            booking["status"] == "requested" and moment <= starts <= moment + timedelta(hours=48)
        ),
        past_unresolved=bool(booking["status"] in ("requested", "confirmed") and ends < moment),
    )


booking_detail = listing.detail_maker(
    "agency_interpreter_bookings", _booking_flags, id_name="booking_id", moment=True
)


def _estimate_cost(hourly_rate_cents: int, starts: datetime, ends: datetime) -> int:
    minutes = (ends - starts).total_seconds() / 60
    # Agencies bill in whole hours with a one-hour minimum.
    billable_hours = max(1, -(-int(minutes) // 60))
    return billable_hours * hourly_rate_cents


def request_booking(
    store: Store,
    actor: str,
    *,
    agency_id: int,
    language: str,
    mode: str = "in_person",
    requested_by_staff_id: int,
    starts_at: object,
    ends_at: object,
    max_booking_hours: int,
    matter_id: int | None = None,
    person_id: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    language = validation.require_language(language)
    mode = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    max_booking_hours = validation.require_int(max_booking_hours, "max_booking_hours", 1, 168)
    if ends - starts > timedelta(hours=max_booking_hours):
        raise ValidationError(
            f"booking exceeds the clinic limit max_booking_hours={max_booking_hours}"
        )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        agency = agency_detail(conn, agency_id)
        if agency["status"] != "active":
            raise StateError(f"interpreter agency {agency_id} is {agency['status']}")
        if language not in agency["language_list"]:
            raise RuleError(f"agency {agency['code']} does not cover language {language}")
        if mode not in agency["mode_list"]:
            raise RuleError(f"agency {agency['code']} does not cover mode {mode}")
        helpers.active_staff(conn, requested_by_staff_id)
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if person_id is not None and int(matter["person_id"]) != person_id:
                raise RuleError("matter does not belong to the named person")
        helpers.check_ref(conn, "persons", person_id)
        cost = _estimate_cost(int(agency["hourly_rate_cents"]), starts, ends)
        booking_id = helpers.insert_audited(
            conn,
            actor,
            "agency_interpreter_bookings",
            "agency.booking_request",
            "agency_id language mode matter_id person_id requested_by_staff_id "
            "starts_at ends_at cost_cents note",
            (
                agency_id,
                language,
                mode,
                matter_id,
                person_id,
                requested_by_staff_id,
                starts.isoformat(),
                ends.isoformat(),
                cost,
                note,
            ),
            audit_detail=language,
        )
        return booking_detail(conn, booking_id, as_of=starts)


def confirm_booking(
    store: Store,
    actor: str,
    booking_id: int,
    *,
    interpreter_name: str,
    confirmation_ref: str,
    at: object = None,
) -> Record:
    actor, interpreter_name = helpers.actor_text(actor, interpreter_name, "interpreter_name")
    confirmation_ref = validation.require_text(confirmation_ref, "confirmation_ref", max_len=120)
    moment = validation.parse_datetime(at, "at") if at is not None else datetime.now(timezone.utc)
    validation.require_moment_not_future(moment, "at")
    with store.write() as conn:
        booking = helpers.get_row(conn, "agency_interpreter_bookings", booking_id)
        if booking["status"] != "requested":
            raise StateError(f"agency booking {booking_id} is {booking['status']}")
        folded = validation.normalize_name(interpreter_name)
        others = helpers.overlapping_rows(
            conn.execute(
                "SELECT id, interpreter_name, starts_at, ends_at"
                " FROM agency_interpreter_bookings"
                " WHERE id != ? AND status = 'confirmed'",
                (booking_id,),
            ).fetchall(),
            datetime.fromisoformat(str(booking["starts_at"])),
            datetime.fromisoformat(str(booking["ends_at"])),
        )
        for other in others:
            if validation.normalize_name(str(other["interpreter_name"])) == folded:
                raise RuleError("that interpreter is already confirmed for an overlapping booking")
        history.remember(conn, "agency_interpreter_bookings", booking, moment)
        helpers.update_fields(
            conn,
            "agency_interpreter_bookings",
            booking_id,
            status="confirmed",
            interpreter_name=interpreter_name,
            confirmation_ref=confirmation_ref,
        )
        helpers.audit(
            conn, actor, "agency.booking_confirm", "agency_interpreter_bookings", booking_id, ""
        )
        return booking_detail(conn, booking_id, as_of=moment)


def resolve_booking(
    store: Store,
    actor: str,
    booking_id: int,
    *,
    outcome: str,
    at: object = None,
    cost_cents: int | None = None,
    reason: str = "",
) -> Record:
    """Complete, cancel or no-show a booking."""
    actor, outcome = helpers.actor_choice(
        actor, outcome, "outcome", ("completed", "cancelled", "no_show")
    )
    moment = validation.parse_datetime(at, "at") if at is not None else datetime.now(timezone.utc)
    validation.require_moment_not_future(moment, "at")
    reason = validation.optional_text(reason, "reason")
    if outcome == "cancelled" and not reason:
        raise ValidationError("cancelling an agency booking requires a reason")
    if cost_cents is not None:
        cost_cents = validation.require_int(
            cost_cents, "cost_cents", minimum=0, maximum=100_000_000
        )
    with store.write() as conn:
        booking = helpers.get_row(conn, "agency_interpreter_bookings", booking_id)
        if booking["status"] not in ("requested", "confirmed"):
            raise StateError(f"agency booking {booking_id} is {booking['status']}")
        if outcome in ("completed", "no_show") and booking["status"] != "confirmed":
            raise RuleError(f"only a confirmed booking can be recorded {outcome}")
        if outcome in ("completed", "no_show") and moment < datetime.fromisoformat(
            str(booking["starts_at"])
        ):
            raise ValidationError(
                f"starts_at {booking['starts_at']} has not happened yet; "
                f"a booking cannot be recorded {outcome} before it starts"
            )
        final_cost = int(booking["cost_cents"])
        if outcome == "cancelled":
            final_cost = cost_cents if cost_cents is not None else 0
        elif cost_cents is not None:
            final_cost = cost_cents
        history.remember(conn, "agency_interpreter_bookings", booking, moment)
        helpers.update_audited(
            conn,
            actor,
            "agency_interpreter_bookings",
            booking_id,
            "agency.booking_resolve",
            "status cost_cents cancel_reason",
            (outcome, final_cost, reason),
            audit_detail=outcome,
        )
        return booking_detail(conn, booking_id, as_of=moment)


list_agencies = listing.detail_lister(
    "interpreter_agencies|code|status:str?", agency_detail, ("choice:status", AGENCY_STATUSES)
)


list_bookings = listing.detail_lister(
    "agency_interpreter_bookings|starts_at, id|status:str? agency_id:int? language:str? "
    "as_of:object",
    booking_detail,
    (
        "choice:status;language:language;moment;parent:agency_id:interpreter_agencies",
        BOOKING_STATUSES,
    ),
)


def agency_report(store: Store, *, as_of: object = None) -> Record:
    moment = (
        validation.parse_datetime(as_of, "as_of")
        if as_of is not None
        else datetime.now(timezone.utc)
    )
    bookings = list_bookings(store, as_of=moment)
    # Report entries omit interpreter names and confirmation references.
    entries = helpers.project_all(
        bookings,
        "booking_id=id agency_code language mode status starts_at ends_at "
        "duration_minutes cost_cents unconfirmed_soon past_unresolved",
    )
    by_language: dict[str, dict[str, int]] = {}
    for entry in entries:
        bucket = by_language.setdefault(
            str(entry["language"]), {"bookings": 0, "completed": 0, "cost_cents": 0}
        )
        bucket["bookings"] += 1
        if entry["status"] == "completed":
            bucket["completed"] += 1
            bucket["cost_cents"] += int(entry["cost_cents"])
    confirmed_or_done = sum(
        1 for e in entries if e["status"] in ("confirmed", "completed", "no_show")
    )
    no_shows = sum(1 for e in entries if e["status"] == "no_show")
    return {
        "as_of": moment.isoformat(),
        "bookings": entries,
        "by_language": by_language,
        "unconfirmed_soon": helpers.flagged(entries, "unconfirmed_soon"),
        "past_unresolved": helpers.flagged(entries, "past_unresolved"),
        "totals": {
            "bookings": len(entries),
            **helpers.field_totals(entries, "status", "requested confirmed completed cancelled"),
            "no_shows": no_shows,
            "no_show_rate_percent": (
                round(100 * no_shows / confirmed_or_done) if confirmed_or_done else 0
            ),
            "committed_cost_cents": sum(
                int(e["cost_cents"]) for e in entries if e["status"] in ("requested", "confirmed")
            ),
            "completed_cost_cents": sum(
                int(e["cost_cents"]) for e in entries if e["status"] == "completed"
            ),
            **helpers.flag_totals(entries, "unconfirmed_soon past_unresolved"),
        },
    }
