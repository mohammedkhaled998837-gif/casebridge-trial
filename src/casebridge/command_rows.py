"""Command declarations: the Command/ExtraArg types and row builders.

Split from command_spec at the file-size seam: this module holds the
declaration types and the ``group``/``override`` row builders;
parser derivation and dispatch stay in command_spec, which
re-exports these names.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from . import entries
from .store import Store

_NO_DEFAULT: Any = object()


@dataclass(frozen=True)
class ExtraArg:
    """A parser argument with no same-named signature parameter.

    Used for parser-only options the handler ignores (``unused``) and
    for ``**kwargs`` session parameters declared with their defaults.
    """

    name: str
    integer: bool = False
    flag: bool = False
    required: bool = False
    help: entries.OptText = None
    default: Any = _NO_DEFAULT
    unused: bool = False
    param: str = ""
    parser_default: Any = _NO_DEFAULT

    def __post_init__(self) -> None:
        # Frozen dataclasses hash their fields for the _derived cache;
        # list defaults (append arguments) become tuples.
        if isinstance(self.default, list):
            object.__setattr__(self, "default", tuple(self.default))
        if isinstance(self.parser_default, list):
            object.__setattr__(self, "parser_default", tuple(self.parser_default))


@dataclass(frozen=True)
class Command:
    """One CLI command bound to a domain function by module and name."""

    name: str
    help: str
    module: ModuleType
    function: str
    rename: tuple[tuple[str, str], ...] = ()
    negate: tuple[str, ...] = ()
    negate_any: tuple[tuple[str, tuple[str, ...]], ...] = ()
    keep: tuple[str, ...] = ()
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    help_text: tuple[tuple[str, str], ...] = ()
    defaults: tuple[tuple[str, Any], ...] = ()
    exclude: tuple[str, ...] = ()
    extra: tuple[ExtraArg, ...] = ()
    order: tuple[str, ...] = ()
    split_csv: tuple[str, ...] = ()
    integer: tuple[str, ...] = ()
    floats: tuple[str, ...] = ()
    text: tuple[str, ...] = ()
    option_names: tuple[tuple[str, str], ...] = ()
    boolean_optional: tuple[str, ...] = ()
    yes_no: tuple[str, ...] = ()
    not_required: tuple[str, ...] = ()
    choices: tuple[tuple[str, tuple[str, ...]], ...] = ()
    append: tuple[str, ...] = ()
    custom: Callable[[Store, str, argparse.Namespace], object] | None = None

    def __post_init__(self) -> None:
        if any(isinstance(value, list) for _dest, value in self.defaults):
            object.__setattr__(
                self,
                "defaults",
                tuple(
                    (dest, tuple(value) if isinstance(value, list) else value)
                    for dest, value in self.defaults
                ),
            )


#: One plain command row under ``group``: ``"name: help"``, or
#: ``"name=function: help"`` when the function name does not derive
#: from the command name.
Row = str | tuple[str, str] | tuple[str, str, str]


@dataclass(frozen=True)
class Override:
    """A command row carrying signature-external facts for ``group``.

    ``facts`` are ``Command`` keyword arguments (keep, rename, extra,
    custom, ...); an unknown fact name fails at import when ``group``
    builds the ``Command``, so a typo cannot slip through silently.
    """

    name: str
    help: str
    function: str
    facts: tuple[tuple[str, Any], ...] = ()


def override(name: str, help: str, function: str, **facts: Any) -> Override:
    """Declare a command row with signature-external facts."""
    return Override(name, help, function, tuple(facts.items()))


def _derive_function(module: ModuleType, name: str) -> str:
    """Function name for a ``(name, help)`` row, from the command name.

    ``report-<x>`` derives ``<x>_report``; ``<noun>-<verb>`` derives
    ``<verb>_<noun>`` with the noun pluralised when the module carries
    that name (``thing-list`` -> ``list_things``). Later candidates
    drop leading noun segments the module name already carries
    (``equality-profile-set`` -> ``set_profile``), then the plain
    ``<noun>_<verb>`` join. Exactly one candidate may exist on the
    module: none is a declaration error (a typo cannot slip through
    silently) and more than one is ambiguous, so adding a function
    later cannot silently rebind an existing command.
    """
    parts = name.split("-")
    candidates: entries.StrList = []

    def verb_forms(verb: str, base: str) -> None:
        candidates.extend([f"{verb}_{base}", f"{verb}_{base}s", f"{verb}_{base}es"])
        if base.endswith("y"):
            candidates.append(f"{verb}_{base[:-1]}ies")

    if parts[0] == "report" and len(parts) > 1:
        candidates.append("_".join(parts[1:]) + "_report")
    if len(parts) >= 2:
        verb = parts[-1]
        for start in range(len(parts) - 1):
            verb_forms(verb, "_".join(parts[start:-1]))
        candidates.append("_".join(parts))
        if parts[0] == "report":
            candidates.extend("_".join(parts[start:]) + "_report" for start in range(2, len(parts)))
    existing = [
        candidate
        for candidate in dict.fromkeys(candidates)
        if callable(getattr(module, candidate, None))
    ]
    if len(existing) == 1:
        return existing[0]
    if existing:
        raise ValueError(
            f"ambiguous function for command {name!r} on {module.__name__}: {existing!r}"
        )
    raise ValueError(f"cannot derive function for command {name!r} on {module.__name__}")


def _valid_name(name: str) -> bool:
    """A CLI command name: lowercase letter, then letters/digits/hyphens."""
    return (
        bool(name)
        and name[0].islower()
        and all(char in "abcdefghijklmnopqrstuvwxyz0123456789-" for char in name)
    )


_LIST_FACTS = frozenset(
    {
        "keep",
        "negate",
        "required",
        "optional",
        "exclude",
        "order",
        "split_csv",
        "integer",
        "floats",
        "text",
        "boolean_optional",
        "yes_no",
        "not_required",
        "append",
    }
)


def _fact_value(word: str) -> object:
    """A declared default: ``None``, an integer, or a bare word."""
    if word == "None":
        return None
    if word == "[]":
        return []
    try:
        return int(word)
    except ValueError:
        return word


def _parse_fact(segment: str, row: str) -> tuple[str, object]:
    """Parse one ``| fact payload`` segment of a command row.

    List facts take comma-separated identifiers (``keep a,b``);
    ``rename``/``option_names`` take ``a>b`` pairs; ``defaults``
    takes ``name=value`` pairs separated by ``;`` (values may carry
    commas; ``[]`` is an empty list default); ``negate_any``/``choices`` take
    ``name=a+b``; ``help_text`` takes ``name=free text`` (one per
    segment, so the text may carry commas); ``extra`` takes
    ``name=default`` (``name==default`` also sets the parser
    default) or ``name:flag+unused`` entries. Anything else
    refuses, so a typo cannot slip through silently.
    """
    fact, _, payload = segment.partition(" ")
    items = [item.strip() for item in payload.split(",")] if payload else []
    if fact in _LIST_FACTS:
        if (
            not items
            or len(set(items)) != len(items)
            or not all(item.isidentifier() for item in items)
        ):
            raise ValueError(f"malformed command row {row!r}; bad {fact} list")
        return fact, tuple(items)
    if fact in ("rename", "option_names"):
        pairs = []
        for item in items:
            source, arrow, target = item.partition(">")
            if not arrow or not source.isidentifier() or not target.isidentifier():
                raise ValueError(f"malformed command row {row!r}; want {fact} a>b")
            pairs.append((source, target))
        if not pairs or len({source for source, _ in pairs}) != len(pairs):
            raise ValueError(f"malformed command row {row!r}; empty or duplicate {fact}")
        return fact, tuple(pairs)
    if fact == "defaults":
        default_pairs: list[tuple[str, object]] = []
        for item in [part.strip() for part in payload.split(";") if part.strip()]:
            name, equals, value = item.partition("=")
            if not equals or not name.isidentifier():
                raise ValueError(f"malformed command row {row!r}; want defaults name=value")
            default_pairs.append((name, _fact_value(value)))
        if not default_pairs or len({name for name, _ in default_pairs}) != len(default_pairs):
            raise ValueError(f"malformed command row {row!r}; empty or duplicate defaults")
        return fact, tuple(default_pairs)
    if fact in ("negate_any", "choices"):
        choice_pairs: list[tuple[str, tuple[str, ...]]] = []
        for item in items:
            name, equals, values = item.partition("=")
            choices = values.split("+")
            if not equals or not name.isidentifier() or not all(c.isidentifier() for c in choices):
                raise ValueError(f"malformed command row {row!r}; want {fact} name=a+b")
            choice_pairs.append((name, tuple(choices)))
        if not choice_pairs or len({name for name, _ in choice_pairs}) != len(choice_pairs):
            raise ValueError(f"malformed command row {row!r}; empty or duplicate {fact}")
        return fact, tuple(choice_pairs)
    if fact == "help_text":
        name, equals, text = payload.partition("=")
        if not equals or not name.isidentifier() or not text:
            raise ValueError(f"malformed command row {row!r}; want help_text name=text")
        return fact, ((name, text),)
    if fact == "extra":
        extras = []
        for item in items:
            name, colon, flags = item.partition(":")
            if colon:
                flag_names = flags.split("+")
                if (
                    not name.isidentifier()
                    or len(set(flag_names)) != len(flag_names)
                    or not all(
                        flag in ("flag", "unused", "integer", "required") for flag in flag_names
                    )
                ):
                    raise ValueError(f"malformed command row {row!r}; bad extra flags")
                extras.append(
                    ExtraArg(
                        name,
                        integer="integer" in flag_names,
                        flag="flag" in flag_names,
                        required="required" in flag_names,
                        unused="unused" in flag_names,
                    )
                )
            elif item.isidentifier():
                extras.append(ExtraArg(item))
            else:
                name, equals, value = item.partition("=")
                if not equals or not name.isidentifier():
                    raise ValueError(f"malformed command row {row!r}; want extra name=default")
                if value.startswith("="):
                    both = _fact_value(value[1:])
                    extras.append(ExtraArg(name, default=both, parser_default=both))
                else:
                    extras.append(ExtraArg(name, default=_fact_value(value)))
        if not extras or len({extra.name for extra in extras}) != len(extras):
            raise ValueError(f"malformed command row {row!r}; empty or duplicate extra")
        return fact, tuple(extras)
    raise ValueError(f"malformed command row {row!r}; unknown fact {fact!r}")


def _parse_row(row: str) -> tuple[str, str, str | None, dict[str, object]]:
    """Split a ``"name[=function]: help[ | fact ...]"`` row."""
    head, separator, rest = row.partition(": ")
    name, equals, function = head.partition("=")
    help_text, *segments = rest.split(" | ")
    if (
        not separator
        or not help_text
        or not _valid_name(name)
        or (equals and not function.isidentifier())
    ):
        raise ValueError(f"malformed command row {row!r}; want 'name[=function]: help'")
    facts: dict[str, object] = {}
    for segment in segments:
        fact, value = _parse_fact(segment, row)
        if fact in facts:
            if fact == "help_text":
                merged = facts[fact] + value  # type: ignore[operator]
                if len({name for name, _ in merged}) != len(merged):
                    raise ValueError(f"malformed command row {row!r}; duplicate help_text")
                facts[fact] = merged
                continue
            raise ValueError(f"malformed command row {row!r}; duplicate fact {fact!r}")
        facts[fact] = value
    return name, help_text, function or None, facts


def group(module: ModuleType, *rows: Row | Override | Command) -> tuple[Command, ...]:
    """Declare one domain module's commands, stating the module once.

    Plain rows are ``"name: help"``, or ``"name=function: help"``
    when the function does not derive from the command name; several
    plain rows may be declared as one block string, one row per line
    (blank lines ignored), interleaved freely with override rows. A
    row may carry signature-external facts as ``| fact payload``
    segments after the help (see ``_parse_fact``); facts the row
    grammar cannot state (``custom``) stay ``override(...)`` rows,
    and a full ``Command`` (its own module field must be this
    module) passing through unchanged. Order is preserved exactly.
    """
    commands: list[Command] = []
    seen_names: set[str] = set()

    def _append(command: Command) -> None:
        if command.name in seen_names:
            raise ValueError(f"duplicate command {command.name!r} in group")
        seen_names.add(command.name)
        commands.append(command)

    for row in rows:
        if isinstance(row, Command):
            if row.module is not module:
                raise ValueError(f"command {row.name!r} grouped under the wrong module")
            commands.append(row)
        elif isinstance(row, Override):
            _append(Command(row.name, row.help, module, row.function, **dict(row.facts)))
        elif isinstance(row, tuple):  # core sets; same validation as string rows
            if len(row) not in (2, 3) or not _valid_name(row[0]) or not row[1]:
                raise ValueError(f"malformed command row {row!r}; want (name, help[, function])")
            if len(row) == 3 and not row[2].isidentifier():
                raise ValueError(f"malformed command row {row!r}; want (name, help[, function])")
            tuple_function = row[2] if len(row) == 3 else _derive_function(module, row[0])
            _append(Command(row[0], row[1], module, tuple_function))
        else:
            logical: entries.StrList = []
            base_indent: int | None = None
            for raw_line in row.splitlines():
                stripped = raw_line.strip()
                if not stripped:
                    continue
                indent = len(raw_line) - len(raw_line.lstrip())
                if base_indent is None:
                    base_indent = indent
                if logical and (stripped.startswith("|") or indent > base_indent):
                    logical[-1] += " " + stripped
                else:
                    logical.append(stripped)
            parsed = 0
            for line in logical:
                parsed += 1
                name, help_text, function, facts = _parse_row(line)
                _append(
                    Command(
                        name,
                        help_text,
                        module,
                        function or _derive_function(module, name),
                        **facts,  # type: ignore[arg-type]
                    )
                )
            if not parsed:
                raise ValueError(f"malformed command row {row!r}; want 'name[=function]: help'")
    return tuple(commands)


def groups(*pairs: tuple[ModuleType, Row | Override | Command]) -> tuple[Command, ...]:
    """Declare several modules' commands as ``(module, rows)`` pairs.

    Each pair is one ``group`` call stated in two lines instead of
    five; order is preserved exactly and command names must be
    unique across the whole declaration, not just within a pair.
    """
    commands: list[Command] = []
    seen_names: set[str] = set()
    for module, rows in pairs:
        for command in group(module, rows):
            if command.name in seen_names:
                raise ValueError(f"duplicate command {command.name!r} in groups")
            seen_names.add(command.name)
            commands.append(command)
    return tuple(commands)
