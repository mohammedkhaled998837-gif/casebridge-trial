"""Pure input validation helpers. No I/O, no database access."""

import re
import unicodedata
from datetime import date, datetime, timezone

from .entries import OptText, Record, StrList
from .errors import ValidationError

ISSUE_AREAS = ("housing", "immigration", "family", "benefits", "employment", "consumer", "other")
STAFF_ROLES = ("attorney", "paralegal", "intake_worker", "supervisor", "coordinator", "interpreter")
LEAD_ROLES = ("supervisor", "coordinator")
URGENCIES = ("low", "normal", "high", "emergency")
DEADLINE_KINDS = ("filing", "hearing", "document", "internal", "follow_up")
APPOINTMENT_MODES = ("in_person", "phone", "video")
# Administrative closure categories recorded by staff for reporting.
# They describe how work ended operationally, not an assessment of
# any case's merits.
OUTCOME_CODES = tuple(
    "advice_only negotiated_settlement "
    "formal_decision withdrawn referred_out client_uncontactable other".split()
)
VOLUNTEER_STATUSES = tuple("applicant screening training active paused exited rejected".split())
TRAINING_KINDS = ("induction", "safeguarding", "confidentiality", "role_specific", "refresher")
REQUIRED_TRAINING = ("induction", "safeguarding", "confidentiality")
SUPERVISION_OUTCOMES = ("satisfactory", "action_needed", "concern")
GRANT_STATUSES = ("applied", "awarded", "active", "closed", "rejected")
FEEDBACK_CHANNELS = ("paper", "phone", "online", "in_person", "sms")
RETENTION_RECORD_TYPES = ("matter", "intake", "document", "referral")
RETENTION_ACTIONS = ("review", "archive", "destroy")
OUTREACH_LOCATION_KINDS = tuple(
    "community_venue partner_office library school health_centre mobile_stop other".split()
)
OUTREACH_VISIT_STATUSES = ("planned", "confirmed", "completed", "cancelled")
QA_REVIEW_TYPES = ("file_review", "intake_audit", "deadline_audit", "closure_review")
QA_REVIEW_STATUSES = ("scheduled", "in_progress", "completed", "action_required", "closed")
QA_ITEM_RESULTS = ("pending", "pass", "fail", "not_applicable")
QA_OVERALL = ("good", "satisfactory", "needs_improvement", "unsatisfactory")
SAFEGUARDING_CATEGORIES = tuple(
    "child adult_at_risk domestic_abuse self_harm exploitation staff_conduct other".split()
)
SEVERITIES = ("low", "medium", "high", "critical")
SAFEGUARDING_SEVERITIES = SEVERITIES
SEVERITIES_3 = ("low", "medium", "high")
PASS_FAIL = ("pass", "fail")
COMPLETION_STATUSES = ("open", "completed", "cancelled")
SERVICE_STATUSES = ("in_service", "out_of_service", "retired")
ACTIVE_PAUSED_ENDED = ("active", "paused", "ended")
ACTIVE_CLOSED = ("active", "closed")
ACTIVE_RETIRED = ("active", "retired")
DRAFT_OPEN_CLOSED = ("draft", "open", "closed")
OPEN_DONE_DROPPED = ("open", "done", "dropped")
SAFEGUARDING_STATUSES = ("reported", "triaged", "investigating", "action_plan", "closed")
SAFEGUARDING_OUTCOMES = tuple(
    "no_further_action support_plan referred_external staff_process other".split()
)
BOARD_ROLES = ("chair", "vice_chair", "treasurer", "secretary", "trustee")
MEETING_KINDS = ("board", "committee", "agm", "extraordinary")
MEETING_STATUSES = ("scheduled", "held", "cancelled")
ATTENDANCE_KINDS = ("present", "apologies", "absent")
DECISION_CATEGORIES = ("finance", "policy", "operations", "people", "risk", "other")
DECISION_STATUSES = ("approved", "rejected", "deferred", "implemented")
LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(-[a-z]{2})?$")
# ISO 639-1 assigned two-letter codes (BCP 47 / RFC 5646 primary subtag
# registry). An unassigned code such as "xx" is a typo that would never
# cover any client, so it is refused by name instead of stored silently.
ISO_639_1 = frozenset(
    "aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce "
    "ch co cr cs cu cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr "
    "fy ga gd gl gn gu gv ha he hi ho hr ht hu hy ia id ie ig ii ik io is it "
    "iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo "
    "lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny "
    "oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl "
    "sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty "
    "ug uk ur uz ve vi vo wa wo xh yi yo za zh zu".split()
)


def _refuse_invisible_characters(text: str, field: str) -> None:
    """Refuse control and bidi-override characters in entered text.

    A NUL in a name (a damaged or binary copy saved as CSV) was stored
    and exported back out, where other programs truncate the name; an
    ESC is a terminal escape when staff list records; a bidi override
    (U+202E) makes the screen show a different name than the one
    stored, defeating the human conflict check. Tab and newline stay
    legal (multi-line summaries), as do ZWNJ/ZWJ in ordinary names.
    The character itself is never echoed back into the message.
    """
    for char in text:
        code = ord(char)
        if (
            (code < 0x20 and char not in "\t\n\r")
            or 0x7F <= code <= 0x9F
            or 0x202A <= code <= 0x202E
            or 0x2066 <= code <= 0x2069
        ):
            raise ValidationError(
                f"{field} contains an invisible control character "
                f"(U+{code:04X}); retype the value without it"
            )


def require_text(value: object, field: str, *, max_len: int = 300) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-blank string")
    text = value.strip()
    _refuse_invisible_characters(text, field)
    if len(text) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters")
    return text


def optional_text(value: object, field: str, *, max_len: int = 1000) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    text = value.strip()
    _refuse_invisible_characters(text, field)
    if len(text) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters")
    return text


def require_contact(value: object, field: str = "contact") -> str:
    """A contact is an email or a phone number, never free text.

    Import already refuses a malformed contact; the edit path must too,
    or a typo silently replaces a working contact.
    """
    text = optional_text(value, field, max_len=200)
    if not text:
        return text
    if "@" in text:
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
            return text
    elif re.fullmatch(r"\+?[0-9][0-9 \-()]{5,}", text) and sum(ch.isdigit() for ch in text) >= 7:
        return text
    raise ValidationError(
        f"{field} must be an email like sam@example.org or a phone number: {text!r}"
    )


def require_choice(value: object, field: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise ValidationError(f"{field} must be one of: {', '.join(choices)}")
    return str(value)


def require_int(value: object, field: str, minimum: int, maximum: int) -> int:
    # bool is a subclass of int; reject it so JSON true never becomes 1.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer")
    if not minimum <= value <= maximum:
        raise ValidationError(f"{field} must be between {minimum} and {maximum}")
    return value


# The documented shapes only. date/datetime.fromisoformat also accept
# ISO week dates (2026-W01-1, which is 2025-12-29) and the basic form
# (20260105); either one silently moves a deadline or appointment to a
# different day than the one written, so the shape is pinned first.
_DATE_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_SHAPE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})?$"
)


def datetime_text_shape_ok(text: str) -> bool:
    """True for the documented YYYY-MM-DDTHH:MM shape (offset optional)."""
    return bool(_DATETIME_SHAPE.match(text))


def parse_date(value: object, field: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not _DATE_SHAPE.match(value.strip()):
        raise ValidationError(f"{field} must be an ISO date (YYYY-MM-DD, e.g. 2026-01-05)")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValidationError(
            f"{field} must be an ISO date (YYYY-MM-DD, e.g. 2026-01-05)"
        ) from None


def today() -> date:
    """The one today every future-date refusal asks.

    No setting and no environment variable moves it. Tests pin
    this one function in conftest so old scenarios written in 2027
    still record; default days and as-of reports keep the real
    calendar day, so a due date in 2027 does not turn overdue in
    a test written before it.
    """
    return date.today()


def refusal_today(clinic_day: date | None = None) -> date:
    """The limit a future-date refusal compares against.

    A refusal whose day is a clinic day (an intake received at the
    clinic) passes that clinic's today, so an intake received after
    clinic midnight is not refused because the device still says
    yesterday. While today() is the real calendar day the clinic
    day decides, ahead of or behind the device. When a test pins
    today() the pinned day alone decides, for clinic refusals too,
    so a scenario written in 2027 still records; the clinic day is
    still computed first, so a bad timezone name is still refused
    by name.
    """
    pinned = today()
    if clinic_day is None or pinned != date.today():
        return pinned
    return clinic_day


def require_not_future(day: date, field: str) -> date:
    """A movement that already happened cannot be dated tomorrow.

    Shared by every money entry that records a past event (a receipt,
    a refund, a petty spend); planned dates (deadlines, bookings)
    never pass through here.
    """
    if day > today():
        raise ValidationError(f"{field} cannot be in the future: {day.isoformat()}")
    return day


def require_moment_not_future(moment: datetime, field: str) -> datetime:
    """The datetime form of require_not_future.

    A step recorded as already done (a confirmation, a completion, a
    cancellation) cannot carry a moment that has not happened yet;
    otherwise a booking scheduled next week could be completed today
    by naming next week's moment, and its cost would land in today's
    totals. Planned moments (the booking itself) never pass here.
    """
    # A moment later today has not happened either. The clock check
    # applies only while today() is the real calendar day; when a
    # test pins today() ahead, the pinned day alone decides, so a
    # scenario written in 2027 still records.
    if moment.date() > today() or (today() == date.today() and moment > datetime.now(timezone.utc)):
        raise ValidationError(f"{field} cannot be in the future: {moment.isoformat()}")
    return moment


def optional_date(value: object, field: str) -> date | None:
    """Parse an optional ISO date; ``None`` stays ``None``.

    The declared form of ``parse_date(value, field) if value is not
    None else None``; parse errors are exactly ``parse_date``'s.
    """
    return parse_date(value, field) if value is not None else None


def optional_iso(value: object, field: str) -> OptText:
    """Parse an optional ISO date to its ISO text; ``None`` stays ``None``."""
    parsed = optional_date(value, field)
    return parsed.isoformat() if parsed is not None else None


def as_of_day(value: object, field: str = "as_of") -> date:
    """Parse an optional as-of date; today when omitted.

    The declared form of ``parse_date(value, field) if value is not
    None else date.today()``; parse errors are exactly
    ``parse_date``'s.
    """
    return parse_date(value, field) if value is not None else date.today()


def parse_datetime(value: object, field: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and datetime_text_shape_ok(value.strip()):
        text = value.strip()
        try:
            parsed = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        except ValueError:
            raise ValidationError(
                f"{field} must be an ISO datetime with timezone offset "
                "(e.g. 2026-01-07T10:00:00+02:00)"
            ) from None
    else:
        raise ValidationError(
            f"{field} must be an ISO datetime with timezone offset (e.g. 2026-01-07T10:00:00+02:00)"
        )
    if parsed.tzinfo is None:
        raise ValidationError(
            f"{field} must include your clinic timezone offset (e.g. 2026-01-07T10:00:00+02:00)"
        )
    return parsed


def require_language(value: object, field: str = "language") -> str:
    text = require_text(value, field, max_len=8).lower()
    if not LANGUAGE_RE.match(text):
        raise ValidationError(f"{field} must be a language code such as 'en' or 'es'")
    primary = text.split("-", 1)[0]
    if len(primary) == 2 and primary not in ISO_639_1:
        raise ValidationError(
            f"{field} code '{primary}' is not an assigned ISO 639-1 language "
            "code (BCP 47); check the spelling, e.g. 'ar', 'en', 'pl'"
        )
    return text


def parse_languages(value: object, field: str = "languages") -> StrList:
    """Accept a comma-separated string or a list; return sorted unique codes."""
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, list):
        parts = list(value)
    else:
        raise ValidationError(f"{field} must be a comma-separated list of language codes")
    if not parts:
        raise ValidationError(f"{field} must name at least one language")
    return sorted({require_language(p, field) for p in parts})


def normalize_name(value: str) -> str:
    """Fold a person name for conflict matching.

    Case, accents, punctuation and repeated whitespace must not hide a
    match, and Arabic names stay distinct: "منى علي" never folds to "".
    Invisible format characters (zero-width space, direction marks,
    word joiner) copied from a web page or PDF are dropped, not
    turned into a space, so they cannot split a name in two for
    matching while the stored name keeps them exactly as written.
    """
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(
        c for c in decomposed if not unicodedata.combining(c) and unicodedata.category(c) != "Cf"
    )
    lowered = ascii_only.lower()
    # Apostrophes join ("O'Neil" -> "oneil"); other punctuation separates.
    lowered = lowered.replace("'", "").replace("’", "")
    cleaned = "".join(c if c.isalnum() else " " for c in lowered)
    return " ".join(cleaned.split())


def identity_key(value: str) -> str:
    """Fold an entered identifier for duplicate matching.

    SQLite ``lower()`` folds ASCII only, so the same bank reference
    written ``Ä-75`` and ``ä-75`` would count as two payments.
    Compatibility-normalise, drop invisible format characters copied
    from a statement, and case-fold in Python instead. Accents and
    punctuation stay significant: ``Ä-75`` is not ``A-75``.
    """
    normalised = unicodedata.normalize("NFKC", value)
    visible = "".join(c for c in normalised if unicodedata.category(c) != "Cf")
    return visible.strip().casefold()


def reject_unknown_fields(record: Record, allowed: set[str], context: str) -> None:
    unknown = sorted(set(record) - allowed)
    if unknown:
        raise ValidationError(f"{context}: unknown field(s): {', '.join(unknown)}")


def require_order(
    later: object,
    earlier: object,
    message: str,
    *,
    strict: bool = False,
    error: type[Exception] = ValidationError,
) -> None:
    """Refuse a date/datetime that falls before another, with ``message``.

    Either operand may be a date, a datetime, an ISO string (stored
    rows) or a number; a missing operand (``None`` or empty) skips the check,
    exactly as the hand-written ``if earlier and later < earlier``
    guards did. ``strict`` also refuses equality (``must be after``).
    Datetime pairs compare as datetimes; other pairs compare by ISO
    text, which orders ISO dates chronologically.
    """
    if later is None or earlier is None or later == "" or earlier == "":
        return
    if isinstance(later, (int, float)) and isinstance(earlier, (int, float)):
        before = later < earlier
        equal = later == earlier
    elif isinstance(later, datetime) and isinstance(earlier, datetime):
        before = later < earlier
        equal = later == earlier
    else:
        later_key = later.isoformat() if isinstance(later, date) else str(later)
        earlier_key = earlier.isoformat() if isinstance(earlier, date) else str(earlier)
        before = later_key < earlier_key
        equal = later_key == earlier_key
    if before or (strict and equal):
        raise error(message)


def require_present(value: object, message: str) -> None:
    """Refuse an empty required value with the declared message."""
    if not value:
        raise ValidationError(message)
