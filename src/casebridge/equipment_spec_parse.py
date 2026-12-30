"""Declaration-block parser for equipment specs.

Split from equipment_spec at the file-size seam: that module holds the
spec dataclass only, this one turns the compact declaration blocks in
the round registries into specs, refusing malformed facts at import.
"""

import re
import textwrap
from dataclasses import fields as dataclass_fields
from typing import cast

from . import entries
from .declared import label_map
from .equipment_spec import EquipmentSpec, Field

# Scalar dataclass fields a header token may set as ``name=value``
# (strings/ints) or ``name`` / ``!name`` (booleans). Derived from the
# dataclass defaults so a new scalar fact is declarable at once;
# tuple facts use the sections below, and free-text facts with spaces
# use rest-of-line sections.
_SCALARS = {
    item.name: type(item.default)
    for item in dataclass_fields(EquipmentSpec)
    if item.name != "singular" and isinstance(item.default, (str, int, bool))
}
_REST_SECTIONS = label_map(
    """
label: label_override
labels: labels_override
lifecycle_label: lifecycle_label
sound: sound_parts
count_overdue_sql: count_overdue_sql
    """
)
_TOKEN_SECTIONS = frozenset(
    {
        "commands",
        "statuses",
        "list_filters",
        "attention_no_skip",
        "event_order",
        "event_arg_order",
        "register_order",
        "add_order",
        "insert_order",
        "record_validation_order",
        "date_fields",
        "required_metrics",
        "required_fields",
        "add_raw_fields",
        "add_none_fields",
        "outcome_choices",
        "flag_keys_override",
    }
)
_PAIR_SECTIONS = frozenset({"attention_skip_flags", "attention_skip_unless_flags"})
_SEVERITIES = frozenset({"high", "medium", "low"})
_ORDER_VOCABULARY = {
    "register_order": frozenset({"text", "fields", "dates", "status", "interval", "last"}),
    "add_order": frozenset({"text", "premises", "location", "fields", "dates", "interval", "last"}),
    "insert_order": frozenset({"text", "fields", "dates", "status", "interval", "last"}),
    "event_order": frozenset({"outcome", "metrics", "flags"}),
    "event_arg_order": frozenset({"by", "outcome", "on", "metrics", "flags"}),
    "record_validation_order": frozenset({"outcome", "on", "metrics", "detail", "pre", "note"}),
}
_SCALAR_VALUE = re.compile(r"[A-Za-z0-9_.\-{}]*\Z")


def _spec_int(token: str, row: str) -> int:
    try:
        return int(token)
    except ValueError:
        raise ValueError(f"malformed spec row {row!r}; {token!r} is not an integer") from None


def _spec_fields(
    tokens: entries.StrList, row: str
) -> tuple[tuple[Field, ...], tuple[tuple[int, int], ...]]:
    """Parse ``name=default[lo..hi]`` tokens into fields and ranges.

    A trailing ``!`` marks an unset handler default outside the
    validated range (e.g. an expected value of 0 where supplied
    values start at 1); without it the default must lie in range.
    """
    fields: list[Field] = []
    ranges: list[tuple[int, int]] = []
    for token in tokens:
        unset = token.endswith("!")
        name, equals, rest = token.removesuffix("!").partition("=")
        default, bracket, span = rest.partition("[")
        lo, dots, hi = span.removesuffix("]").partition("..")
        if (
            not equals
            or not bracket
            or not span.endswith("]")
            or not dots
            or not name.isidentifier()
        ):
            raise ValueError(f"malformed spec row {row!r}; want name=default[lo..hi]")
        low, high = _spec_int(lo, row), _spec_int(hi, row)
        if low > high:
            raise ValueError(f"malformed spec row {row!r}; range {lo}..{hi} is empty")
        default_value = _spec_int(default, row)
        if unset == (low <= default_value <= high):
            raise ValueError(
                f"malformed spec row {row!r}; default outside {lo}..{hi} needs !"
                if not unset
                else f"malformed spec row {row!r}; ! on in-range default"
            )
        fields.append((name, default_value))
        ranges.append((low, high))
    if not fields or len({name for name, _ in fields}) != len(fields):
        raise ValueError(f"malformed spec row {row!r}; fields missing or duplicated")
    return tuple(fields), tuple(ranges)


def _header_fact(current: dict[str, object], token: str, raw: str) -> None:
    """Apply one header token after the singular to the spec facts."""
    name, equals, value = token.partition("=")
    if name == "id":
        name = "id_arg"
    if name in current:
        raise ValueError(f"duplicate spec fact {token!r} in {raw!r}")
    if name == "interval_range" and equals:
        lo, dots, hi = value.partition("..")
        if not dots:
            raise ValueError(f"malformed spec header {raw!r}; want interval_range=lo..hi")
        low, high = _spec_int(lo, raw), _spec_int(hi, raw)
        if low < 0 or low > high:
            raise ValueError(f"malformed spec header {raw!r}; interval_range is empty")
        current[name] = (low, high)
        return
    kind = _SCALARS.get(name)
    if kind is bool and not equals:
        current[name] = True
    elif token.startswith("!") and _SCALARS.get(token[1:]) is bool and not equals:
        if token[1:] in current:
            raise ValueError(f"duplicate spec fact {token!r} in {raw!r}")
        current[token[1:]] = False
    elif kind is int and equals:
        number = _spec_int(value, raw)
        if (
            name in ("interval", "report_due_default", "due_fixed_days", "report_due_max")
            and number < 0
        ):
            raise ValueError(f"malformed spec header {raw!r}; {name} must be >= 0")
        current[name] = number
    elif kind is str and equals and _SCALAR_VALUE.match(value):
        current[name] = value
    else:
        raise ValueError(f"unknown spec fact {token!r} in {raw!r}")


def _section_fact(
    current: dict[str, object], sections: set[str], name: str, rest: str, raw: str
) -> None:
    """Apply one indented fact line to the spec facts."""
    tokens = rest.split()
    repeated = name in ("help", "bucket", "count_extra")
    if (name in sections and not repeated) or not tokens:
        raise ValueError(f"duplicate or empty spec section {name!r} in {raw!r}")
    target = {
        "available": "available_key",
        "schema": "schema_overrides",
        "text": "text_fields",
        **_REST_SECTIONS,
    }.get(name, name)
    if not repeated and target in current:
        raise ValueError(f"duplicate spec fact {target!r} in {raw!r}")
    sections.add(name)
    if name in ("fields", "metrics"):
        values, ranges = _spec_fields(tokens, raw)
        current[name] = values
        current[f"{name[:-1]}_ranges"] = ranges
    elif name == "flags":
        if len(set(tokens)) != len(tokens) or not all(t.isidentifier() for t in tokens):
            raise ValueError(f"malformed spec row {raw!r}; flags must be identifiers")
        current["flags"] = tuple(tokens)
    elif name == "flag_specs":
        specs: list[tuple[str, str, bool]] = []
        for token in tokens:
            cli, sign, column = token.partition(">")
            if not cli.isidentifier() or (sign and not column.isidentifier()):
                raise ValueError(f"malformed spec row {raw!r}; want cli>column or cli")
            specs.append((cli, column or cli, bool(sign)))
        if len({cli for cli, _c, _i in specs}) != len(specs) or len(
            {column for _cli, column, _i in specs}
        ) != len(specs):
            raise ValueError(f"malformed spec row {raw!r}; duplicate flag spec")
        current["flag_specs"] = tuple(specs)
    elif name == "judgements":
        judged: list[tuple[str, str, bool]] = []
        for token in tokens:
            key, sign, limit = token.partition("<") if "<" in token else token.partition(">")
            if not sign or not key.isidentifier() or not limit.isidentifier():
                raise ValueError(f"malformed spec row {raw!r}; want key<limit or key>limit")
            judged.append((key, limit, sign == "<"))
        if len({key for key, _limit, _reach in judged}) != len(judged):
            raise ValueError(f"malformed spec row {raw!r}; duplicate judgement key")
        current["judgements"] = tuple(judged)
    elif name == "available" and len(tokens) == 1 and tokens[0].isidentifier():
        current["available_key"] = tokens[0]
    elif (
        name == "functions"
        and len(tokens) == 4
        and len(set(tokens)) == 4
        and all(t.isidentifier() for t in tokens)
    ):
        current["functions"] = tuple(tokens)
    elif name == "schema":
        overrides = []
        for token in tokens:
            field_name, equals, value = token.partition("=")
            if not equals or not field_name.isidentifier():
                raise ValueError(f"malformed spec row {raw!r}; want name=default")
            overrides.append((field_name, _spec_int(value, raw)))
        if len({item for item, _ in overrides}) != len(overrides):
            raise ValueError(f"malformed spec row {raw!r}; duplicate schema override")
        current["schema_overrides"] = tuple(overrides)
    elif name in _REST_SECTIONS:
        current[_REST_SECTIONS[name]] = rest
    elif name in _TOKEN_SECTIONS:
        vocabulary = _ORDER_VOCABULARY.get(name)
        if vocabulary is not None and not set(tokens) <= vocabulary:
            raise ValueError(f"malformed spec row {raw!r}; unknown {name} token")
        if name == "commands" and len(tokens) != 6:
            raise ValueError(f"malformed spec row {raw!r}; want six command names")
        if len(set(tokens)) != len(tokens) or not all(
            all(part.isidentifier() for part in token.split("-")) for token in tokens
        ):
            raise ValueError(f"malformed spec row {raw!r}; want unique name tokens")
        current[name] = tuple(tokens)
    elif name in _PAIR_SECTIONS:
        pairs: list[tuple[str, str]] = []
        for token in tokens:
            key, sign, flag = token.partition(">")
            if not sign or not key.isidentifier() or not flag.isidentifier():
                raise ValueError(f"malformed spec row {raw!r}; want key>flag")
            pairs.append((key, flag))
        if len(set(pairs)) != len(pairs):
            raise ValueError(f"malformed spec row {raw!r}; duplicate pair")
        current[name] = tuple(pairs)
    elif name == "attention_skip_statuses":
        skipped: list[tuple[str, tuple[str, ...]]] = []
        for token in tokens:
            key, colon, statuses = token.partition(":")
            status_values = tuple(statuses.split(","))
            if (
                not colon
                or not key.isidentifier()
                or not all(v.isidentifier() for v in status_values)
            ):
                raise ValueError(f"malformed spec row {raw!r}; want key:status,status")
            skipped.append((key, status_values))
        if len({key for key, _v in skipped}) != len(skipped):
            raise ValueError(f"malformed spec row {raw!r}; duplicate skip key")
        current[name] = tuple(skipped)
    elif name == "text":
        text_fields: list[tuple[str, str]] = []
        choices: list[tuple[str, tuple[str, ...]]] = []
        for token in tokens:
            field_name, equals, rest_value = token.partition("=")
            default, colon, allowed = rest_value.partition(":")
            allowed_values = tuple(allowed.split(",")) if colon else ()
            if (
                not equals
                or not field_name.isidentifier()
                or not default.isidentifier()
                or (colon and (not allowed_values or default not in allowed_values))
                or not all(v.isidentifier() for v in allowed_values)
                or len(set(allowed_values)) != len(allowed_values)
            ):
                raise ValueError(f"malformed spec row {raw!r}; want name=default[:choices]")
            text_fields.append((field_name, default))
            if colon:
                choices.append((field_name, allowed_values))
        if len({item for item, _d in text_fields}) != len(text_fields):
            raise ValueError(f"malformed spec row {raw!r}; duplicate text field")
        current["text_fields"] = tuple(text_fields)
        if choices:
            current["text_choices"] = tuple(choices)
    elif name == "help":
        cast("list[str]", current.setdefault("helps", [])).append(rest)
    elif name == "bucket":
        parts = rest.split(None, 2)
        if len(parts) != 3 or not parts[0].isidentifier() or parts[1] not in _SEVERITIES:
            raise ValueError(f"malformed spec row {raw!r}; want bucket key severity message")
        buckets = cast("list[tuple[str, str, str]]", current.setdefault("buckets", []))
        if any(bucket[0] == parts[0] for bucket in buckets):
            raise ValueError(f"malformed spec row {raw!r}; duplicate bucket key")
        buckets.append((parts[0], parts[1], parts[2]))
    elif name == "count_extra":
        key, _, sql = rest.partition(" ")
        if not key.isidentifier() or not sql.startswith("SELECT "):
            raise ValueError(f"malformed spec row {raw!r}; want count_extra key SELECT ...")
        extra = cast("list[tuple[str, str]]", current.setdefault("count_extra", []))
        if any(item[0] == key for item in extra):
            raise ValueError(f"malformed spec row {raw!r}; duplicate count key")
        extra.append((key, sql))
    elif name == "faulty":
        key, _, message = rest.partition(" ")
        if not key.isidentifier() or not message:
            raise ValueError(f"malformed spec row {raw!r}; want faulty key message")
        current["faulty"] = (key, message)
    else:
        raise ValueError(f"unknown spec section {name!r} in {raw!r}")


def parse_specs(block: str) -> tuple[EquipmentSpec, ...]:
    """Parse equipment specs from a declaration block.

    One spec per unindented header line, facts on indented lines.
    Plain-shape specs (rounds 33-40)::

        overhead-crane id=crane_id interval=365 count_tests add_or
          fields rated_capacity_kg=5000[100..100000] ...
          metrics load_test_kg=5000[0..200000] ...
          flags brake limit_switch horn
          judgements load_short<rated_capacity_kg rope_worn>max_rope_wear_pct
          available available_capacity_kg
          functions add_crane decommission_crane list_overhead_cranes crane_report
          schema test_interval_days=182
          sound thermostat, relief_valve, gauge

    Bespoke specs (rounds 26-32) declare their differing facts:
    header scalars as ``name=value``, booleans as ``name``/``!name``,
    then sections such as ``text fuel=gas:gas,oil``, ``flag_specs
    alarm_untested>alarm_tested stock_discarded`` (``>`` inverts,
    a bare name is a direct finding), six ``help`` lines, ``bucket
    key severity message`` lines, token-list sections named after
    the tuple field (``statuses``, ``event_order`` ...), and
    ``count_extra key SELECT ...``. A fact line may wrap onto lines
    indented four spaces. Unknown, duplicated or missing facts
    refuse at import.
    """
    specs: list[EquipmentSpec] = []
    current: dict[str, object] | None = None
    sections: set[str] = set()

    def finish() -> None:
        if current is None:
            return
        if "helps" in current or "buckets" in current:
            helps = current.get("helps")
            if not isinstance(helps, list) or len(helps) != 6 or "buckets" not in current:
                raise ValueError(f"spec {current['singular']!r} wants six help lines and buckets")
            current["helps"] = tuple(helps)
            current["buckets"] = tuple(cast("list[object]", current["buckets"]))
        else:
            missing = {"fields", "metrics", "flags", "judgements", "available"} - sections
            if missing:
                raise ValueError(f"spec {current['singular']!r} missing {sorted(missing)}")
        if "count_extra" in current:
            current["count_extra"] = tuple(cast("list[object]", current["count_extra"]))
        specs.append(EquipmentSpec(**current))  # type: ignore[arg-type]

    logical: entries.StrList = []
    for raw in textwrap.dedent(block).splitlines():
        if raw.startswith("    ") and logical and raw.strip():
            logical[-1] += ("" if logical[-1].endswith(",") else " ") + raw.strip()
        elif raw.strip():
            logical.append(raw)
    for raw in logical:
        if not raw[0].isspace():
            finish()
            sections = set()
            head = raw.split()
            singular = head[0]
            if not all(part.islower() and part.isalpha() for part in singular.split("-")):
                raise ValueError(f"malformed spec header {raw!r}; want kebab singular")
            if any(spec.singular == singular for spec in specs):
                raise ValueError(f"duplicate spec {singular!r}")
            current = {"singular": singular}
            for token in head[1:]:
                _header_fact(current, token, raw)
            continue
        if current is None:
            raise ValueError(f"spec fact line before any header: {raw!r}")
        name, _, rest = raw.strip().partition(" ")
        _section_fact(current, sections, name, rest, raw)
    finish()
    if not specs:
        raise ValueError("spec block declares no specs")
    for spec in specs:
        field_names = {field_name for field_name, _ in spec.fields}
        if any(limit not in field_names for _key, limit, _reach in spec.judgements):
            raise ValueError(f"spec {spec.singular!r} judgement limit is not a field")
        if not set(spec.required_fields) <= field_names:
            raise ValueError(f"spec {spec.singular!r} required field is not a field")
        if set(spec.required_fields) & set(spec.add_raw_fields):
            raise ValueError(f"spec {spec.singular!r} required field is also raw")
        override_names = field_names | {spec.interval_field}
        if any(name not in override_names for name, _ in spec.schema_overrides):
            raise ValueError(f"spec {spec.singular!r} schema override is not a field")
    return tuple(specs)
