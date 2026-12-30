"""command_spec: signature-derived parser shape and dispatch semantics."""

from __future__ import annotations

import argparse
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from casebridge.command_spec import (
    Command,
    ExtraArg,
    add_commands,
    command_handlers,
    group,
    groups,
    override,
)

CALLS: list[tuple[tuple[Any, ...], dict[str, Any]]] = []


def _record(*args: Any, **kwargs: Any) -> str:
    CALLS.append((args, kwargs))
    return "recorded"


def _add_thing(
    store: object,
    actor: str,
    thing_id: object,
    *,
    code: object,
    kind: object = "other",
    capacity: object = 2,
    expenses_eligible: object = True,
    note: object = "",
) -> str:
    return _record(
        store,
        actor,
        thing_id,
        code=code,
        kind=kind,
        capacity=capacity,
        expenses_eligible=expenses_eligible,
        note=note,
    )


def _list_things(store: object, *, thing_id: int) -> str:
    return _record(store, thing_id=thing_id)


def _module() -> ModuleType:
    module = ModuleType("fake_domain")
    module.add_thing = _add_thing  # type: ignore[attr-defined]
    module.list_things = _list_things  # type: ignore[attr-defined]
    module.things_report = _list_things  # type: ignore[attr-defined]
    return module


COMMANDS = (
    Command(
        "thing-add",
        "add a thing",
        _module(),
        "add_thing",
        rename=(("no_expenses", "expenses_eligible"),),
        negate=("expenses_eligible",),
        keep=("capacity",),
    ),
    Command("thing-list", "list things", _module(), "list_things"),
    Command(
        "thing-custom",
        "custom dispatch",
        _module(),
        "list_things",
        extra=(ExtraArg("path", unused=True),),
        custom=lambda store, actor, args: _record(store, actor, args.path),
    ),
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text)

    add_commands(add, COMMANDS)
    return parser


def test_parser_shape_derives_from_signature() -> None:
    parsed = _parser().parse_args(["thing-add", "7", "--code", "T-1", "--no-expenses"])
    assert parsed.thing_id == 7
    assert parsed.code == "T-1"
    assert parsed.kind is None
    assert parsed.capacity is None
    assert parsed.no_expenses is True
    listed = _parser().parse_args(["thing-list", "3"])
    assert listed.thing_id == 3


def test_dispatch_omits_defaults_but_keeps_explicit_zero() -> None:
    CALLS.clear()
    args = SimpleNamespace(thing_id=7, code="T-1", kind="", capacity=0, no_expenses=True, note=None)
    handlers = command_handlers("STORE", "ACTOR", args, COMMANDS)  # type: ignore[arg-type]
    assert handlers["thing-add"]() == "recorded"
    # kind="" falls back to the signature default (old `or` handler);
    # capacity=0 is kept (old `is not None` handler); note=None omitted.
    assert CALLS == [
        (
            ("STORE", "ACTOR", 7),
            {"code": "T-1", "kind": "other", "capacity": 0, "expenses_eligible": False, "note": ""},
        )
    ]


def test_dispatch_resolves_target_on_module_at_call_time() -> None:
    module = _module()
    commands = (Command("thing-list", "list things", module, "list_things"),)
    handlers = command_handlers("STORE", "ACTOR", SimpleNamespace(thing_id=3), commands)  # type: ignore[arg-type]
    CALLS.clear()
    module.list_things = lambda store, *, thing_id: _record(store, swapped=thing_id)  # type: ignore[attr-defined]
    handlers["thing-list"]()
    assert CALLS == [(("STORE",), {"swapped": 3})]


def test_custom_dispatch_and_unused_extra() -> None:
    CALLS.clear()
    args = SimpleNamespace(thing_id=3, path="out.md")
    handlers = command_handlers("STORE", "ACTOR", args, COMMANDS)  # type: ignore[arg-type]
    handlers["thing-custom"]()
    assert CALLS == [(("STORE", "ACTOR", "out.md"), {})]
    parsed = _parser().parse_args(["thing-custom", "3", "--path", "out.md"])
    assert parsed.path == "out.md"


def test_dispatch_passes_falsy_required_values() -> None:
    CALLS.clear()
    args = SimpleNamespace(
        thing_id=0, code="", kind=None, capacity=None, no_expenses=False, note=None
    )
    handlers = command_handlers("STORE", "ACTOR", args, COMMANDS)  # type: ignore[arg-type]
    handlers["thing-add"]()
    assert CALLS[0][0] == ("STORE", "ACTOR", 0)
    assert CALLS[0][1]["code"] == ""


def test_float_choices_and_append_arguments() -> None:
    def _measure(store: object, *, value: object, verdict: object, tags: object) -> str:
        return _record(store, value=value, verdict=verdict, tags=tags)

    module = _module()
    module.measure = _measure  # type: ignore[attr-defined]
    commands = (
        Command(
            "thing-measure",
            "measure a thing",
            module,
            "measure",
            floats=("value",),
            choices=(("verdict", ("yes", "no")),),
            append=("tags",),
        ),
    )
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text)

    add_commands(add, commands)
    parsed = parser.parse_args(
        ["thing-measure", "--value", "1.5", "--verdict", "yes", "--tags", "a", "--tags", "b"]
    )
    assert parsed.value == 1.5
    assert parsed.verdict == "yes"
    assert parsed.tags == ["a", "b"]
    CALLS.clear()
    handlers = command_handlers("STORE", "ACTOR", parsed, commands)  # type: ignore[arg-type]
    handlers["thing-measure"]()
    assert CALLS == [(("STORE",), {"value": 1.5, "verdict": "yes", "tags": ["a", "b"]})]


def _options(
    store: object,
    actor: str,
    *,
    device_id: object = "",
    recipient: object = "",
    active: bool = True,
    recommend: object = None,
    organisation: object,
) -> str:
    return _record(
        store,
        actor,
        device_id=device_id,
        recipient=recipient,
        active=active,
        recommend=recommend,
        organisation=organisation,
    )


def test_text_option_names_boolean_optional_yes_no_not_required() -> None:
    module = _module()
    module.options = _options  # type: ignore[attr-defined]
    commands = (
        Command(
            "thing-options",
            "options",
            module,
            "options",
            text=("device_id",),
            option_names=(("recipient", "to"),),
            boolean_optional=("active",),
            yes_no=("recommend",),
            not_required=("organisation",),
        ),
    )
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    add_commands(lambda name, help_text, sub=sub: sub.add_parser(name, help=help_text), commands)
    parsed = parser.parse_args(
        ["thing-options", "--device-id", "007", "--to", "sam", "--no-active", "--recommend", "yes"]
    )
    assert parsed.device_id == "007"  # text: not coerced to int
    assert parsed.recipient == "sam"  # --to lands on recipient dest
    assert parsed.active is False  # BooleanOptionalAction
    assert parsed.organisation is None  # not_required despite no default
    CALLS.clear()
    handlers = command_handlers("STORE", "ACTOR", parsed, commands)  # type: ignore[arg-type]
    handlers["thing-options"]()
    assert CALLS[0][1]["recommend"] is True  # yes_no converts to bool
    assert CALLS[0][1]["active"] is False  # explicit --no-active dispatched
    parsed_no = parser.parse_args(["thing-options", "--recommend", "no"])
    CALLS.clear()
    command_handlers("STORE", "ACTOR", parsed_no, commands)["thing-options"]()  # type: ignore[arg-type]
    assert CALLS[0][1]["recommend"] is False
    parsed_none = parser.parse_args(["thing-options"])
    CALLS.clear()
    command_handlers("STORE", "ACTOR", parsed_none, commands)["thing-options"]()  # type: ignore[arg-type]
    assert CALLS[0][1]["recommend"] is None


def test_auto_rename_conventions() -> None:
    def transition_thing(
        store: object, actor: str, thing_id: int, *, to_status: object, full_name: object = ""
    ) -> str:
        return _record(store, actor, thing_id, to_status=to_status, full_name=full_name)

    module = _module()
    module.transition_thing = transition_thing  # type: ignore[attr-defined]
    commands = (
        Command("thing-transition", "move a thing", module, "transition_thing"),
        Command(
            "thing-move",
            "move a thing with --to",
            module,
            "transition_thing",
            option_names=(("to_status", "to"),),
        ),
    )
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    add_commands(lambda name, help_text: sub.add_parser(name, help=help_text), commands)
    parsed = parser.parse_args(["thing-transition", "7", "--status", "open", "--name", "Ada"])
    assert parsed.status == "open"
    assert parsed.name == "Ada"
    CALLS.clear()
    command_handlers("STORE", "ACTOR", parsed, commands)["thing-transition"]()  # type: ignore[arg-type]
    assert CALLS[0][1] == {"to_status": "open", "full_name": "Ada"}
    moved = parser.parse_args(["thing-move", "7", "--to", "closed"])
    assert moved.to_status == "closed"


def test_unknown_overrides_refuse() -> None:
    import pytest

    module = _module()
    for kwargs in (
        {"keep": ("nope",)},
        {"negate": ("nope",)},
        {"split_csv": ("nope",)},
        {"yes_no": ("nope",)},
        {"not_required": ("nope",)},
        {"exclude": ("nope",)},
    ):
        commands = (Command("thing-list", "list things", module, "list_things", **kwargs),)
        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers(dest="command", required=True)
        with pytest.raises(ValueError, match="unknown argument overrides"):
            add_commands(
                lambda name, help_text, sub=sub: sub.add_parser(name, help=help_text), commands
            )


def test_group_declares_module_once_and_preserves_order() -> None:
    module = _module()
    full = Command("thing-add", "add a thing", module, "add_thing", keep=("capacity",))
    commands = group(module, "thing-list=list_things: list things", full)
    assert commands == (Command("thing-list", "list things", module, "list_things"), full)
    with pytest.raises(ValueError, match="wrong module"):
        group(_module(), full)


def test_group_override_row_carries_facts() -> None:
    module = _module()
    commands = group(module, override("thing-add", "add a thing", "add_thing", keep=("capacity",)))
    assert commands == (
        Command("thing-add", "add a thing", module, "add_thing", keep=("capacity",)),
    )
    with pytest.raises(TypeError):
        group(module, override("thing-add", "add a thing", "add_thing", bogus_fact=1))


def test_group_derives_function_from_command_name() -> None:
    module = _module()
    commands = group(
        module, "thing-add: add a thing", "thing-list: list things", "report-things: things report"
    )
    assert [c.function for c in commands] == ["add_thing", "list_things", "things_report"]
    module.set_profile = _add_thing  # type: ignore[attr-defined]
    module.pathway_readiness = _add_thing  # type: ignore[attr-defined]
    derived = group(module, "equality-profile-set: set a profile", "pathway-readiness: readiness")
    assert [c.function for c in derived] == ["set_profile", "pathway_readiness"]
    with pytest.raises(ValueError, match="cannot derive function"):
        group(module, "thing-vanish: vanish a thing")
    module.set_equality_profile = _add_thing  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="ambiguous function"):
        group(module, "equality-profile-set: set a profile")


def test_group_string_rows_refuse_malformed() -> None:
    module = _module()
    for row in (
        "thing-list list things",
        "thing-list: ",
        ": list things",
        "Thing-List: list things",
        "thing-list=not a function: list things",
        "thing-list=: list things",
    ):
        with pytest.raises(ValueError, match="malformed command row"):
            group(module, row)
    # Help may itself contain ": " after the first separator.
    commands = group(module, "thing-list: list things: all of them")
    assert commands[0].help == "list things: all of them"


def test_group_tuple_rows_refuse_malformed() -> None:
    module = _module()
    for row in (
        ("thing-list", "list things", "list_things", "EXTRA"),
        ("THING LIST", "list things", "list_things"),
        ("thing-list", "list things", "not a fn"),
        ("thing-list",),
        (),
        ("thing-list", ""),
    ):
        with pytest.raises(ValueError, match="malformed command row"):
            group(module, row)  # type: ignore[arg-type]
    for row in ("-thing: x", "9thing: x"):
        with pytest.raises(ValueError, match="malformed command row"):
            group(module, row)


def test_group_block_rows_preserve_order_and_refuse_malformed() -> None:
    module = _module()
    commands = group(
        module,
        """
        thing-add: add a thing

        thing-list: list things
        """,
        override("thing-report", "things report", "things_report", keep=("capacity",)),
        "report-things: things report",
    )
    assert [c.name for c in commands] == [
        "thing-add",
        "thing-list",
        "thing-report",
        "report-things",
    ]
    with pytest.raises(ValueError, match="malformed command row"):
        group(module, "thing-add: add a thing\nnot a row\n")
    with pytest.raises(ValueError, match="malformed command row"):
        group(module, "  \n\n")


def test_group_row_facts_parse_and_refuse_malformed() -> None:
    module = _module()
    commands = group(
        module,
        "thing-add: add a thing | keep capacity | rename consent>consent_to_contact"
        " | negate consent_to_contact | defaults display_name=;threshold=5"
        ";owner=None;modes=a,b;item=[]"
        " | help_text codes=comma-separated codes, e.g. a,b"
        " | extra absent:flag+unused,topic=other",
    )
    (command,) = commands
    assert command.keep == ("capacity",)
    assert command.rename == (("consent", "consent_to_contact"),)
    assert command.negate == ("consent_to_contact",)
    assert command.defaults == (
        ("display_name", ""),
        ("threshold", 5),
        ("owner", None),
        ("modes", "a,b"),
        ("item", ()),
    )
    assert command.help_text == (("codes", "comma-separated codes, e.g. a,b"),)
    assert command.extra[0].name == "absent" and command.extra[0].flag and command.extra[0].unused
    assert command.extra[1].default == "other"
    for row in (
        "thing-add: add | bogus x",
        "thing-add: add | keep",
        "thing-add: add | keep not-an-ident",
        "thing-add: add | rename a",
        "thing-add: add | keep a | keep b",
        "thing-add: add | extra x:bogus",
    ):
        with pytest.raises(ValueError, match="malformed command row"):
            group(module, row)


def test_group_row_facts_refuse_duplicates() -> None:
    module = _module()
    for row in (
        "thing-add: add | keep a,a",
        "thing-add: add | rename a>b,a>c",
        "thing-add: add | defaults x=1;x=2",
        "thing-add: add | extra x=1,x=2",
        "thing-add: add | help_text x=one | help_text x=two",
        "thing-add: add | choices x=a+b,x=c+d",
        "thing-add: add | extra x:flag+flag",
    ):
        with pytest.raises(ValueError, match="malformed command row"):
            group(module, row)
    with pytest.raises(ValueError, match="duplicate command"):
        group(module, "thing-add: add\nthing-add: add again")


def test_groups_pairs_preserve_order_and_refuse_cross_duplicates() -> None:
    first, second = _module(), _module()
    commands = groups(
        (first, "thing-add: add a thing"), (second, override("other-add", "add other", "add_other"))
    )
    assert [command.name for command in commands] == ["thing-add", "other-add"]
    assert [command.module for command in commands] == [first, second]
    with pytest.raises(ValueError, match="duplicate command"):
        groups((first, "thing-add: add"), (second, "thing-add: add again"))
