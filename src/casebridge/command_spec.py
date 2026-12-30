"""Declarative CLI commands for the bespoke rounds, derived from signatures.

Rounds 8-25 each copied two units per domain set: a parser module
repeating ``add_argument`` calls and a handlers module repeating
dispatch lambdas that map ``args`` onto the domain function. Almost
every fact those units need is already declared once in the domain
function's signature -- parameter names and order, which are required,
integer and boolean types, and the defaults the old handlers applied
with ``args.x or default`` / ``args.x if args.x is not None else
default`` (both defaults always equalled the signature default).

So each command is declared once in ``commands_<domain>`` as its name,
help text and target function, plus only the facts the signature
cannot carry. Plain commands sharing one domain module are declared
as ``"name: help"`` rows under ``group(module, ...)`` (or
``"name=function: help"`` when the function does not derive from the
command name) so the module is stated once per domain instead of once
per command; a command carrying signature-external facts is an
``override(...)`` row inside its group. Those facts are: renamed options (the
transition convention
``--status`` -> ``to_status`` and a few like it are derived, see
``_AUTO_RENAME``), negated
flags (``--no-expenses`` -> ``expenses_eligible``), values that must
reach the function even when falsy (``keep``: the old ``is not None``
handlers, where an explicit ``0`` is a real value), options forced
required or forced into ``--optional`` form, argument help and parser
defaults, excluded parameters, parser-only extra arguments, argument
order where it differed from the signature, comma-split options,
integer options whose parameter is validated as ``object``, and the
one genuinely bespoke dispatch (``custom``).

Dispatch preserves the old handler semantics exactly: a keyword whose
parsed value is ``None`` is omitted so the signature default applies;
a falsy value for a parameter with a truthy default is likewise
omitted (the old ``or default``), unless the parameter is in ``keep``.
Identifier arguments (``*_id``) are integers, matching the schema.
The target function is resolved on its module at dispatch time, so
tests can substitute domain functions exactly as with the old lambdas.
"""

from __future__ import annotations

import argparse
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Any

from .entries import OptText, Record

if TYPE_CHECKING:
    from .store import Store

from .command_rows import (
    _NO_DEFAULT,
    Command as Command,
    ExtraArg as ExtraArg,
    Override as Override,
    Row as Row,
    group as group,
    groups as groups,
    override as override,
)
from .declared import label_map
from .settings import parse_money_minor

Add = Callable[[str, str], argparse.ArgumentParser]
Handlers = dict[str, Callable[[], object]]


# Parameter -> CLI dest conventions applied when a command declares no
# rename for the parameter and no other parameter already owns the dest.
# ``to_status`` is skipped when an override (option_names) addresses the
# dest by its parameter name, e.g. the ``--to`` transition commands.
_AUTO_RENAME = label_map(
    """
to_status: status
to_stage: stage
full_name: name
outcome_code: outcome
    """
)


@dataclass(frozen=True)
class _Arg:
    dest: str
    param: OptText
    default: Any
    positional_cli: bool
    positional_call: bool
    integer: bool
    flag: bool
    required: bool
    help: OptText
    parser_default: Any
    unused: bool = False
    derived: bool = False
    floating: bool = False
    choices: tuple[str, ...] = ()
    append: bool = False
    option_name: str = ""
    boolean_optional: bool = False
    yes_no: bool = False


def _annotation_name(annotation: object) -> str:
    if isinstance(annotation, str):
        return annotation
    return getattr(annotation, "__name__", str(annotation))


def _is_integer(dest: str, annotation: str, default: Any) -> bool:
    return (
        annotation in ("int", "int | None")
        or dest.endswith("_id")
        or (isinstance(default, int) and not isinstance(default, bool))
    )


@cache
def _derived(command: Command) -> tuple[bool, tuple[_Arg, ...]]:
    target = getattr(command.module, command.function)
    parameters = list(inspect.signature(target).parameters.values())
    actor = len(parameters) > 1 and parameters[1].name == "actor"
    parameters = parameters[2:] if actor else parameters[1:]
    rename = dict(command.rename)
    dest_of = {param: dest for dest, param in command.rename}
    parameter_names = {parameter.name for parameter in parameters}
    for param, dest in _AUTO_RENAME.items():
        if (
            param in parameter_names
            and param not in dest_of
            and dest not in parameter_names
            and dest not in rename
            and param not in dict(command.option_names)
        ):
            dest_of[param] = dest
    help_text = dict(command.help_text)
    defaults = dict(command.defaults)
    choices = dict(command.choices)
    option_names = dict(command.option_names)
    derived_names = {param for param, _sources in command.negate_any}
    args: list[_Arg] = []
    for parameter in parameters:
        if parameter.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        if parameter.name in command.exclude:
            continue
        dest = dest_of.get(parameter.name, parameter.name)
        annotation = _annotation_name(parameter.annotation)
        flag = (
            annotation in ("bool", "bool | None")
            or isinstance(parameter.default, bool)
            or parameter.name in command.negate
        ) and parameter.name not in command.yes_no
        positional_cli = (
            parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
            or (
                not actor
                and len(parameters) == 1
                and parameter.name.endswith("_id")
                and parameter.default is inspect.Parameter.empty
            )
        ) and dest not in command.optional
        args.append(
            _Arg(
                dest=dest,
                param=parameter.name,
                default=parameter.default,
                positional_cli=positional_cli,
                positional_call=parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD,
                integer=(
                    _is_integer(dest, annotation, parameter.default) or dest in command.integer
                )
                and dest not in command.text,
                flag=flag,
                required=(
                    not positional_cli
                    and not flag
                    and dest not in command.not_required
                    and (parameter.default is inspect.Parameter.empty or dest in command.required)
                ),
                help=help_text.get(dest),
                parser_default=defaults.get(dest, _NO_DEFAULT),
                derived=parameter.name in derived_names,
                floating=dest in command.floats,
                choices=choices.get(dest, ()),
                append=dest in command.append,
                option_name=option_names.get(dest, ""),
                boolean_optional=dest in command.boolean_optional,
                yes_no=parameter.name in command.yes_no,
            )
        )
    for extra in command.extra:
        args.append(
            _Arg(
                dest=extra.name,
                param=None if extra.unused else (extra.param or extra.name),
                default=(
                    extra.default if extra.default is not _NO_DEFAULT else inspect.Parameter.empty
                ),
                positional_cli=False,
                positional_call=False,
                integer=(
                    extra.integer
                    or extra.name.endswith("_id")
                    or (isinstance(extra.default, int) and not isinstance(extra.default, bool))
                ),
                flag=extra.flag,
                required=extra.required,
                help=extra.help,
                parser_default=extra.parser_default,
                unused=extra.unused,
            )
        )
    known = {arg.dest for arg in args} | set(rename)
    unknown = (
        set(command.required)
        | set(command.optional)
        | set(command.integer)
        | set(help_text)
        | set(defaults)
        | set(command.floats)
        | set(command.text)
        | set(choices)
        | set(command.append)
        | set(option_names)
        | set(command.boolean_optional)
        | set(command.not_required)
    ) - known
    known_params = {arg.param for arg in args if arg.param is not None}
    unknown |= (
        set(command.keep) | set(command.negate) | set(command.split_csv) | set(command.yes_no)
    ) - known_params
    unknown |= set(command.exclude) - {parameter.name for parameter in parameters}
    if unknown:
        raise ValueError(f"{command.name}: unknown argument overrides {sorted(unknown)}")
    if command.order:
        visible = [arg.dest for arg in args if not arg.derived]
        if sorted(command.order) != sorted(visible):
            raise ValueError(f"{command.name}: order does not cover its arguments")
        rank = {dest: index for index, dest in enumerate(command.order)}
        args.sort(key=lambda arg: rank.get(arg.dest, len(rank)))
    return actor, tuple(args)


def _money_arg(raw: str, dest: str, currency: str = "") -> int:
    try:
        return parse_money_minor(raw, field=dest, currency=currency)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def add_commands(add: Add, commands: tuple[Command, ...], currency: str = "") -> None:
    """Register every declared command's parser arguments."""
    for command in commands:
        _actor, args = _derived(command)
        parser = add(command.name, command.help)
        for arg in args:
            if arg.derived:
                continue
            kwargs: Record = {}
            if arg.boolean_optional:
                kwargs["action"] = argparse.BooleanOptionalAction
            elif arg.flag:
                kwargs["action"] = "store_true"
                if arg.parser_default is not _NO_DEFAULT:
                    kwargs["default"] = arg.parser_default
            elif not arg.positional_cli:
                if arg.append:
                    kwargs["action"] = "append"
                    kwargs["default"] = []
                if arg.integer and arg.dest.endswith("_cents"):
                    kwargs["type"] = lambda raw, dest=arg.dest: _money_arg(raw, dest, currency)
                elif arg.integer:
                    kwargs["type"] = int
                elif arg.floating:
                    kwargs["type"] = float
                if arg.choices:
                    kwargs["choices"] = list(arg.choices)
                if arg.required:
                    kwargs["required"] = True
                if arg.parser_default is not _NO_DEFAULT:
                    kwargs["default"] = (
                        list(arg.parser_default)
                        if arg.append and isinstance(arg.parser_default, tuple)
                        else arg.parser_default
                    )
            elif arg.integer and arg.dest.endswith("_cents"):
                kwargs["type"] = lambda raw, dest=arg.dest: _money_arg(raw, dest, currency)
            elif arg.integer:
                kwargs["type"] = int
            elif arg.floating:
                kwargs["type"] = float
            if arg.integer and arg.dest.endswith("_cents"):
                money_help = (
                    "money: plain 75 = 75.00 whole units, stored in the chosen "
                    "currency's minor units (ISO 4217; pass --currency, e.g. JPY/KWD/EGP)"
                )
                kwargs["help"] = f"{arg.help} ({money_help})" if arg.help else money_help
            elif arg.help is not None:
                kwargs["help"] = arg.help
            if arg.option_name:
                kwargs["dest"] = arg.dest
            if arg.positional_cli:
                name = arg.dest
            elif arg.option_name:
                name = "--" + arg.option_name
            else:
                name = "--" + arg.dest.replace("_", "-")
            parser.add_argument(name, **kwargs)


def _invoke(command: Command, store: Store, actor: str, args: argparse.Namespace) -> object:
    if command.custom is not None:
        return command.custom(store, actor, args)
    actor_flag, derived = _derived(command)
    target = getattr(command.module, command.function)
    positional: list[Any] = [store]
    if actor_flag:
        positional.append(actor)
    keywords: Record = {}
    negate_any = dict(command.negate_any)
    for arg in derived:
        if arg.unused or arg.param is None:
            continue
        if arg.derived:
            keywords[arg.param] = not any(getattr(args, source) for source in negate_any[arg.param])
            continue
        raw = getattr(args, arg.dest)
        if arg.yes_no:
            keywords[arg.param] = None if raw is None else raw == "yes"
        elif arg.boolean_optional and raw is not None:
            # Explicit --no-... is a real value, never default-omitted.
            keywords[arg.param] = raw
        elif arg.positional_call:
            positional.append(raw)
        elif arg.param in command.negate:
            keywords[arg.param] = not raw
        elif arg.param in command.split_csv:
            keywords[arg.param] = [part for part in raw.split(",") if part.strip()]
        elif arg.required:
            keywords[arg.param] = raw
        elif raw is None and arg.default is not inspect.Parameter.empty:
            continue
        elif (
            not raw
            and arg.default is not inspect.Parameter.empty
            and arg.default
            and arg.param not in command.keep
        ):
            continue
        else:
            keywords[arg.param] = raw
    return target(*positional, **keywords)


def command_handlers(
    store: Store, actor: str, args: argparse.Namespace, commands: tuple[Command, ...]
) -> Handlers:
    """Build the dispatch table for every declared command."""
    handlers: Handlers = {}
    for command in commands:

        def handler(command: Command = command) -> object:
            return _invoke(command, store, actor, args)

        handlers[command.name] = handler
    return handlers
