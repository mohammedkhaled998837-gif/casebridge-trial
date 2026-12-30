"""Domain-specific lifecycle hooks for bespoke equipment rounds.

Rounds 32-40 declare judgements in the spec; rounds 29-31 pass these
hooks from their domain modules so equipment_engine can own the shared
lifecycle skeleton while each domain keeps only its own judgements.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from . import entries
from .entries import Conn, Record, Row
from .errors import ValidationError

Item = Record
Values = dict[str, int]
Flags = dict[str, bool]


@dataclass(frozen=True)
class LifecycleHooks:
    """Domain-specific judgements for bespoke equipment rounds.

    ``derived_early``/``derived_mid`` add register-derived detail keys
    before the due keys / after the overdue key; ``derived`` adds
    latest-event keys after the ``latest_<metric>`` keys, receiving
    the latest event row as a dict (or None). ``metric_checks`` runs
    after the first ``metric_checks_after`` metric range validations
    (all of them by default), preserving the original interleaving, ``pre_record`` after the failed-
    outcome defects check, and ``record_checks`` inside the write
    transaction after the decommissioned check (pass checks included;
    the hook itself gates on outcome). ``sound`` decides in-use vs
    out-of-service after an event. Report hooks declare the entry
    keys, the truthy bucket keys (a predicate overrides truthiness)
    and an optional aggregate (key, function, position) where
    position is "before_due" or "after_never".
    """

    derived_early: Callable[[Item], None] | None = None
    derived_mid: Callable[[Item], None] | None = None
    derived: Callable[[Item, Item | None], None] | None = None
    metric_checks: Callable[[Values], None] | None = None
    metric_checks_after: int | None = None  # metrics validated before the hook
    pre_record: Callable[[Values, Flags, str], None] | None = None
    record_checks: Callable[[Row, Values, Flags, str], None] | None = None
    sound: Callable[[Row, Values, Flags, str], bool] | None = None
    # Declared pass checks / sound conditions (parser below), mutually
    # exclusive with the callable hooks they replace. ``pre_rules``
    # runs where ``pre_record`` did (no register row yet, so bounds are
    # integer literals); ``record_rules`` where ``record_checks`` did;
    # ``sound_rules`` decides sound with the outcome gate the engine adds.
    pre_rules: str = ""
    record_rules: str = ""
    sound_rules: str = ""
    # Declared latest-event detail: ``latest_fields`` copies declared
    # fields where ``derived_latest`` ran; ``derived_flags`` derives
    # declared boolean flags (``derived_limits`` supplies its ``$``
    # bounds) after ``derived``, on items not in the terminal status.
    latest_fields: str = ""
    derived_flags: str = ""
    derived_limits: tuple[int, ...] = ()
    entry_keys: tuple[str, ...] = ()
    buckets: tuple[tuple[str, Callable[[Item], bool] | None], ...] = ()
    aggregate: tuple[str, Callable[[list[Item], list[Item]], int], str] | None = None
    # Earlier-round hooks (26-28). ``derived_pre_due`` adds latest-event
    # keys before the due keys; ``derived_latest`` replaces the generic
    # latest_outcome/latest_<metric> keys; ``derived_late`` runs after
    # the event count with the connection for aggregate queries.
    derived_early_day: Callable[[Item, date], None] | None = None
    derived_pre_due: Callable[[Item, Item | None, date], None] | None = None
    derived_latest: Callable[[Item, Item | None], None] | None = None
    derived_late: Callable[[Item, Conn], None] | None = None
    # ``field_default`` supplies an add field default that depends on the
    # text fields (fridge target by kind); returning None keeps the
    # declared default. ``verdict`` judges a no-outcome event from its
    # measurements; the verdict becomes the outcome hooks see and the
    # audit detail. ``detail_required`` decides whether the private
    # detail text is mandatory, with ``detail_required_message``.
    field_default: Callable[[str, dict[str, str]], int | None] | None = None
    verdict: Callable[[Values, Flags, Row], str] | None = None
    detail_required: Callable[[Values, Flags, str], bool] | None = None
    detail_required_message: str = ""
    # ``record_checks_detail`` is record_checks plus the detail text,
    # for checks that need the register row (warm fridge log).
    # ``status_for`` overrides the sound/unsound status mapping;
    # ``post_insert`` runs inside the write transaction after the
    # event insert and last-date update and returns the status to set
    # (consecutive-warm quarantine, defibrillator readiness refresh).
    record_checks_detail: Callable[[Row, Values, Flags, str, str], None] | None = None
    status_for: Callable[[Row, Values, Flags, str], str] | None = None
    post_insert: Callable[[Conn, int, Row, Values, Flags, str], str | None] | None = None
    # ``record_extra`` adds judged keys to the record result;
    # ``event_extra`` adds derived keys to each listed event row.
    record_extra: Callable[[Item, Values, Flags, str], None] | None = None
    audit_value: Callable[[Row, Values, Flags, str], str] | None = None
    event_extra: Callable[[Item, Row], None] | None = None
    # Report: extra aggregates after the never bucket, a custom
    # due-window bucket (defibrillator expiry), and an unsound-bucket
    # predicate override (not-ready by derived flag, not stored status).
    aggregates: tuple[tuple[str, Callable[[list[Item], list[Item]], Any]], ...] = ()
    due_bucket: tuple[str, Callable[[list[Item], Any, Any], list[Item]]] | None = None
    unsound_predicate: Callable[[Item], bool] | None = None

    def __post_init__(self) -> None:
        """Refuse malformed declarations and callable/declared mixes."""
        if self.pre_rules:
            _parse_record_rules(self.pre_rules, allow_row=False)
            if self.pre_record is not None:
                raise ValueError("pre_rules and pre_record are mutually exclusive")
        if self.record_rules:
            _parse_record_rules(self.record_rules, allow_row=True)
            if self.record_checks is not None:
                raise ValueError("record_rules and record_checks are mutually exclusive")
        if self.sound_rules:
            _parse_conditions(self.sound_rules, allow_row=True)
            if self.sound is not None or self.status_for is not None or self.post_insert:
                raise ValueError("sound_rules excludes sound/status_for/post_insert")
        if self.latest_fields:
            if self.derived_latest is not None:
                raise ValueError("latest_fields and derived_latest are mutually exclusive")
            entries.latest_fields({}, None, self.latest_fields)
        if self.derived_flags or self.derived_limits:
            entries.latest_flags({}, None, False, self.derived_flags, *self.derived_limits)


# Declared conditions: ``flag:name``, ``!flag:name``, ``name<op>other``,
# ``name+name<op>other``, ``name-name<op>other`` or ``abs:name<op>other``
# where <op> is <=, >=, <, > or == and other is an integer literal or a
# register (row) field. A pass-check block holds one check per line,
# "conditions | message"; every condition must hold on a pass, in the
# declared order, exactly as the hand-written guards raised.
Condition = tuple[str, str, str, str]
_OPERATORS = ("<=", ">=", "==", "<", ">")


def _parse_conditions(spec: str, *, allow_row: bool) -> list[Condition]:
    conditions: list[Condition] = []
    for token in spec.split():
        if token.startswith(("flag:", "!flag:")):
            negate = token.startswith("!")
            name = token[6:] if negate else token[5:]
            if not name.isidentifier():
                raise ValueError(f"invalid declared condition {token!r}")
            conditions.append(("notflag" if negate else "flag", name, "", ""))
            continue
        absolute = token.startswith("abs:")
        body = token[4:] if absolute else token
        operator, left, right = "", body, ""
        for candidate in _OPERATORS:
            if candidate in body:
                left, _found, right = body.partition(candidate)
                operator = candidate
                break
        parts = left.replace("-", "+").split("+")
        if (
            not operator
            or not right
            or len(parts) > 2
            or not all(part.isidentifier() for part in parts)
            or (absolute and len(parts) != 1)
            or not (right.lstrip("-").isdigit() or (allow_row and right.isidentifier()))
        ):
            raise ValueError(f"invalid declared condition {token!r}")
        conditions.append(("abs" if absolute else "value", left, operator, right))
    if not conditions:
        raise ValueError(f"invalid declared conditions {spec!r}")
    return conditions


def _parse_record_rules(block: str, *, allow_row: bool) -> list[tuple[list[Condition], str]]:
    checks: list[tuple[list[Condition], str]] = []
    for line in block.splitlines():
        line = line.strip()
        if not line:
            continue
        conditions, separator, message = line.partition(" | ")
        if not separator or not message.strip():
            raise ValueError(f"invalid declared pass check {line!r}")
        checks.append((_parse_conditions(conditions, allow_row=allow_row), message.strip()))
    if not checks:
        raise ValueError(f"invalid declared pass checks {block!r}")
    return checks


def _condition_holds(condition: Condition, row: Row | None, values: Values, flags: Flags) -> bool:
    kind, left, operator, right = condition
    if kind == "flag":
        return bool(flags[left])
    if kind == "notflag":
        return not flags[left]
    if "+" in left:
        first, second = left.split("+")
        actual = values[first] + values[second]
    elif "-" in left:
        first, second = left.split("-")
        actual = values[first] - values[second]
    else:
        actual = values[left]
    if kind == "abs":
        actual = abs(actual)
    bound = int(right) if right.lstrip("-").isdigit() else int(row[right])  # type: ignore[index]
    if operator == "<=":
        return actual <= bound
    if operator == ">=":
        return actual >= bound
    if operator == "==":
        return actual == bound
    if operator == "<":
        return actual < bound
    return actual > bound


def run_pass_checks(block: str, row: Row | None, values: Values, flags: Flags) -> None:
    """Raise the declared message for the first failing pass check."""
    for conditions, message in _parse_record_rules(block, allow_row=row is not None):
        if not all(_condition_holds(c, row, values, flags) for c in conditions):
            raise ValidationError(message)


def sound_holds(spec: str, row: Row, values: Values, flags: Flags) -> bool:
    """True when every declared sound condition holds."""
    return all(
        _condition_holds(c, row, values, flags) for c in _parse_conditions(spec, allow_row=True)
    )
