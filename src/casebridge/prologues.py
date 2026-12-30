"""Shared validation prologues: actor, choice, note, int, day pairs.

Each helper validates in exactly the order, with exactly the
field names and error messages, of the hand-written statement
pairs it replaces across the service modules.
"""

from datetime import date

from .errors import ValidationError
from .validation import optional_text, parse_date, require_choice, require_int, require_text


def require_actor(actor: object) -> str:
    """Every mutation is attributed; a blank actor is unusable input."""
    return require_text(actor, "actor", max_len=120)


def actor_code(actor: object, code: object, max_len: int = 60) -> tuple[str, str]:
    """Validate the add-by-code prologue: actor, then upper-cased code.

    Order and error messages are exactly the hand-written pair's.
    """
    return require_actor(actor), require_text(code, "code", max_len=max_len).upper()


def actor_text(actor: object, value: object, field: str, max_len: int = 300) -> tuple[str, str]:
    """Validate the actor, then required text, preserving error order."""
    return require_actor(actor), require_text(value, field, max_len=max_len)


def actor_choice(
    actor: object, value: object, field: str, choices: tuple[str, ...]
) -> tuple[str, str]:
    """Validate the actor, then a declared choice, preserving error order."""
    return require_actor(actor), require_choice(value, field, choices)


def actor_date(actor: object, value: object, field: str) -> tuple[str, date]:
    """Validate the actor, then a required date, preserving error order."""
    return require_actor(actor), parse_date(value, field)


def actor_day(actor: object, value: object, field: str) -> tuple[str, date]:
    """Validate the actor, then a date defaulting to today, preserving order."""
    return require_actor(actor), parse_date(value, field) if value is not None else date.today()


def day_note(value: object, field: str, note: object) -> tuple[date, str]:
    """Validate a day defaulting to today, then the optional note.

    The shared prologue of record functions that take an optional day
    and note without a choice; order and error messages are exactly
    the hand-written pair's.
    """
    day = parse_date(value, field) if value is not None else date.today()
    return day, optional_text(note, "note")


def actor_day_note(actor: object, value: object, field: str, note: object) -> tuple[str, date, str]:
    """Validate actor, day defaulting to today, then the optional note.

    The shared prologue of record functions that take an actor, an
    optional day and a note without a choice; order and error
    messages are exactly the hand-written pair's.
    """
    actor_v, day = actor_day(actor, value, field)
    return actor_v, day, optional_text(note, "note")


def actor_int(
    actor: object, value: object, field: str, minimum: int, maximum: int
) -> tuple[str, int]:
    """Validate the actor, then a bounded integer, preserving error order."""
    return require_actor(actor), require_int(value, field, minimum, maximum)


def actor_upper(actor: object, value: object, field: str, max_len: int) -> tuple[str, str]:
    """Validate the actor, then an upper-cased reference, preserving order."""
    return require_actor(actor), require_text(value, field, max_len=max_len).upper()


def actor_note(actor: object, note: object) -> tuple[str, str]:
    """Validate the actor, then the optional note, preserving order."""
    return require_actor(actor), optional_text(note, "note")


def actor_choice_note(
    actor: object,
    value: object,
    field: str,
    choices: tuple[str, ...],
    note: object,
    note_field: str = "note",
    note_max_len: int = 1000,
) -> tuple[str, str, str]:
    """Validate actor, choice, then optional note, preserving order.

    The shared prologue of transition functions without a day; order
    and error messages are exactly the hand-written pair's.
    """
    actor_v, choice = actor_choice(actor, value, field, choices)
    return actor_v, choice, optional_text(note, note_field, max_len=note_max_len)


def choice_note(
    value: object,
    field: str,
    choices: tuple[str, ...],
    note: object,
    note_field: str = "note",
    note_max_len: int = 1000,
) -> tuple[str, str]:
    """Validate a choice, then an optional note, preserving order."""
    return require_choice(value, field, choices), optional_text(
        note, note_field, max_len=note_max_len
    )


def choice_int(
    value: object,
    field: str,
    choices: tuple[str, ...],
    number: object,
    number_field: str,
    minimum: int,
    maximum: int,
) -> tuple[str, int]:
    """Validate a choice, then a bounded integer, preserving order."""
    return require_choice(value, field, choices), require_int(
        number, number_field, minimum, maximum
    )


def int_pair(
    value: object,
    field: str,
    minimum: int,
    maximum: int,
    other: object,
    other_field: str,
    other_minimum: int,
    other_maximum: int,
) -> tuple[int, int]:
    """Validate two bounded integers in order."""
    return require_int(value, field, minimum, maximum), require_int(
        other, other_field, other_minimum, other_maximum
    )


def transition_inputs(
    actor: object,
    choice: object,
    choices: tuple[str, ...],
    on: object,
    note: object,
    fields: str = "status/on/note",
) -> tuple[str, str, date, str]:
    """Validate the shared transition prologue in declared order.

    Actor, then the chosen outcome/status, then the day (today when
    omitted), then the optional note — the order bespoke transition
    and record functions always validated in, so error precedence is
    unchanged. ``fields`` is ``choice_field/on_field/note_field`` with
    an optional ``:max_len`` on the note field (default 1000); error
    messages keep the caller's field names exactly. A malformed
    declaration refuses instead of silently renaming a field.
    """
    parts = fields.split("/")
    if len(parts) != 3 or not all(parts):
        raise ValidationError(f"invalid transition fields: {fields!r}")
    choice_field, on_field, note_spec = parts
    note_field, sep, max_len = note_spec.partition(":")
    if not note_field or (sep and not max_len.isdigit()):
        raise ValidationError(f"invalid transition fields: {fields!r}")
    actor_v, choice_v, day = choice_day_inputs(
        actor, choice, choices, on, f"{choice_field}/{on_field}"
    )
    return (
        actor_v,
        choice_v,
        day,
        optional_text(note, note_field, max_len=int(max_len) if max_len else 1000),
    )


def choice_day_inputs(
    actor: object, choice: object, choices: tuple[str, ...], on: object, fields: str = "status/on"
) -> tuple[str, str, date]:
    """Validate actor, chosen outcome/status and day, in that order.

    ``fields`` is ``choice_field/on_field``; the day defaults to
    today when omitted and error messages keep the caller's field
    names. A malformed declaration refuses.
    """
    parts = fields.split("/")
    if len(parts) != 2 or not all(parts):
        raise ValidationError(f"invalid transition fields: {fields!r}")
    choice_field, on_field = parts
    return (
        require_actor(actor),
        require_choice(choice, choice_field, choices),
        parse_date(on, on_field) if on is not None else date.today(),
    )


def int_note(
    value: object,
    field: str,
    minimum: int,
    maximum: int,
    note: object,
    note_field: str,
    note_max_len: int = 1000,
) -> tuple[int, str]:
    """Validate a bounded integer, then optional text, preserving order."""
    return require_int(value, field, minimum, maximum), optional_text(
        note, note_field, max_len=note_max_len
    )


def choice_pair(
    value: object,
    field: str,
    choices: tuple[str, ...],
    other: object,
    other_field: str,
    other_choices: tuple[str, ...],
) -> tuple[str, str]:
    """Validate two declared choices in order, preserving error order."""
    return require_choice(value, field, choices), require_choice(other, other_field, other_choices)


def date_pair(value: object, field: str, other: object, other_field: str) -> tuple[date, date]:
    """Validate two required dates in order, preserving error order."""
    return parse_date(value, field), parse_date(other, other_field)


def text_choice(
    value: object,
    field: str,
    other: object,
    other_field: str,
    choices: tuple[str, ...],
    max_len: int = 300,
) -> tuple[str, str]:
    """Validate required text, then a declared choice, preserving order."""
    return require_text(value, field, max_len=max_len), require_choice(other, other_field, choices)


def date_note(
    value: object, field: str, note: object, note_field: str, note_max_len: int = 1000
) -> tuple[date, str]:
    """Validate a required date, then optional text, preserving order."""
    return parse_date(value, field), optional_text(note, note_field, max_len=note_max_len)


def int_choice(
    value: object,
    field: str,
    minimum: int,
    maximum: int,
    other: object,
    other_field: str,
    choices: tuple[str, ...],
) -> tuple[int, str]:
    """Validate a bounded integer, then a declared choice, in order."""
    return require_int(value, field, minimum, maximum), require_choice(other, other_field, choices)


def choice_date(
    value: object, field: str, choices: tuple[str, ...], other: object, other_field: str
) -> tuple[str, date]:
    """Validate a declared choice, then a required date, in order."""
    return require_choice(value, field, choices), parse_date(other, other_field)


def choice_text(
    value: object,
    field: str,
    choices: tuple[str, ...],
    other: object,
    other_field: str,
    max_len: int = 300,
) -> tuple[str, str]:
    """Validate a declared choice, then required text, preserving order."""
    return require_choice(value, field, choices), require_text(other, other_field, max_len=max_len)


def note_int(
    note: object,
    note_field: str,
    value: object,
    field: str,
    minimum: int,
    maximum: int,
    note_max_len: int = 1000,
) -> tuple[str, int]:
    """Validate optional text, then a bounded integer, preserving order."""
    return optional_text(note, note_field, max_len=note_max_len), require_int(
        value, field, minimum, maximum
    )


def text_int(
    value: object,
    field: str,
    other: object,
    other_field: str,
    minimum: int,
    maximum: int,
    max_len: int = 300,
) -> tuple[str, int]:
    """Validate required text, then a bounded integer, preserving order."""
    return require_text(value, field, max_len=max_len), require_int(
        other, other_field, minimum, maximum
    )


def optional_pair(
    first: object,
    first_field: str,
    second: object,
    second_field: str,
    *,
    first_max: int = 1000,
    second_max: int = 1000,
) -> tuple[str, str]:
    """Validate two adjacent optional texts, preserving error order."""
    return optional_text(first, first_field, max_len=first_max), optional_text(
        second, second_field, max_len=second_max
    )
