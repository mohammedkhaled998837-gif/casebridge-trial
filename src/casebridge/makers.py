"""Declared detail/report/retire makers shared by the domain modules.

Split from :mod:`casebridge.listing` at the maker seam; ``listing``
re-exports these names so domain declarations keep one import site.
"""

import inspect
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

from . import helpers, validation
from .entries import Record
from .errors import StateError


# Declared detail/report/retire functions: the bespoke domains repeated
# the same signature-plus-prologue body around one unique core (derived
# flags, report body). A maker restores the exact public signature --
# parameter names, kinds, defaults, annotation strings -- so
# inspect.signature and CLI derivation see the original contract, and
# the domain declares only its table and unique core.
def _maker_signature(
    parameters: list[inspect.Parameter], return_annotation: str = "dict[str, Any]"
) -> inspect.Signature:
    return inspect.Signature(parameters, return_annotation=return_annotation)


def _finish_maker(
    function: Callable[..., Any],
    name: str,
    signature: inspect.Signature,
    return_annotation: str = "Record",
) -> Callable[..., Any]:
    frame = inspect.currentframe()
    caller = frame.f_back.f_back if frame is not None and frame.f_back is not None else None
    if caller is not None:
        function.__module__ = str(caller.f_globals.get("__name__", function.__module__))
    function.__name__ = name
    function.__qualname__ = name
    function.__signature__ = signature  # type: ignore[attr-defined]
    function.__annotations__ = {
        parameter.name: parameter.annotation for parameter in signature.parameters.values()
    } | {"return": return_annotation}
    return function


def detail_maker(
    table: str,
    flags: Callable[..., None],
    *,
    id_name: str,
    moment: bool = False,
    as_of_annotation: str | None = None,
) -> Callable[..., Record]:
    """Declare a ``*_detail(conn, <id>, *, as_of=None)`` function.

    The row is fetched through :func:`detail_row` (lookup errors and
    the as-of day exactly as the hand-written prologue), then
    ``flags(conn, row, day, row_id)`` derives the domain flags in
    place and the row is returned; with ``moment`` the as-of is a
    datetime (now in UTC when omitted, parsed from text when given)
    and the flags receive that moment. The public name derives from
    the flags function: ``_box_flags`` declares ``box_detail``.
    """
    if not id_name.isidentifier() or not flags.__name__.endswith("_flags"):
        raise ValueError(f"bad detail declaration: {table!r} {id_name!r}")
    name = flags.__name__.removeprefix("_").removesuffix("_flags") + "_detail"
    signature = _maker_signature(
        [
            inspect.Parameter(
                "conn", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="sqlite3.Connection"
            ),
            inspect.Parameter(id_name, inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="int"),
            inspect.Parameter(
                "as_of",
                inspect.Parameter.KEYWORD_ONLY,
                default=None,
                annotation=as_of_annotation or ("datetime | None" if moment else "date | None"),
            ),
        ]
    )

    def detail(*args: Any, **kwargs: Any) -> Record:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        conn = bound.arguments["conn"]
        row_id = bound.arguments[id_name]
        if moment:
            as_of = bound.arguments["as_of"]
            when = (
                validation.parse_datetime(as_of, "as_of")
                if isinstance(as_of, str)
                else as_of or datetime.now(timezone.utc)
            )
            row = helpers.row_dict(helpers.get_row(conn, table, row_id))
            flags(conn, row, when, row_id)
        else:
            row, day = helpers.detail_row(conn, table, row_id, bound.arguments["as_of"])
            flags(conn, row, day, row_id)
        return row

    return _finish_maker(detail, name, signature)


def report_maker(body: Callable[..., Record]) -> Callable[..., Record]:
    """Declare a ``*_report(store, *, as_of=None)`` function.

    The as-of day is parsed (today when omitted) exactly as the
    hand-written prologue, then ``body(store, day)`` builds the
    report. The public name derives from the body function:
    ``_archive_report_body`` declares ``archive_report``.
    """
    if not body.__name__.endswith("_report_body"):
        raise ValueError(f"bad report declaration: {body.__name__!r}")
    name = body.__name__.removeprefix("_").removesuffix("_body")
    signature = _maker_signature(
        [
            inspect.Parameter("store", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="Store"),
            inspect.Parameter(
                "as_of", inspect.Parameter.KEYWORD_ONLY, default=None, annotation="object"
            ),
        ]
    )

    def report(*args: Any, **kwargs: Any) -> Record:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        as_of = bound.arguments["as_of"]
        day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
        return body(bound.arguments["store"], day)

    return _finish_maker(report, name, signature)


def retire_maker(
    table: str,
    detail: Callable[..., Record],
    message: str,
    action: str,
    *,
    name: str,
    id_name: str,
    status: str = "retired",
) -> Callable[..., Record]:
    """Declare a retire/close function with the shared guard body.

    Actor and note (required, max 500) validate first, then the row
    must not already carry ``status`` -- refused with ``message``
    (one ``{}`` for the id) -- before the status/note update, the
    audit entry and the detail return, in the hand-written order.
    Domains with extra guards stay hand-written.
    """
    if not id_name.isidentifier() or not name.isidentifier() or message.count("{}") != 1:
        raise ValueError(f"bad retire declaration: {table!r} {name!r}")
    signature = _maker_signature(
        [
            inspect.Parameter("store", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="Store"),
            inspect.Parameter("actor", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="str"),
            inspect.Parameter(id_name, inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="int"),
            inspect.Parameter("note", inspect.Parameter.KEYWORD_ONLY, annotation="str"),
        ]
    )

    def retire(*args: Any, **kwargs: Any) -> Record:
        bound = signature.bind(*args, **kwargs)
        store = bound.arguments["store"]
        row_id = bound.arguments[id_name]
        actor, note = helpers.actor_text(
            bound.arguments["actor"], bound.arguments["note"], "note", 500
        )
        with store.write() as conn:
            row = helpers.get_row(conn, table, row_id)
            if row["status"] == status:
                raise StateError(message.format(row_id))
            helpers.update_fields(conn, table, row_id, status=status, note=note)
            helpers.audit(conn, actor, action, table, row_id, "")
            return detail(conn, row_id)

    return _finish_maker(retire, name, signature)


def attention_maker(body: Callable[..., None]) -> Callable[..., list[Record]]:
    """Declare a ``*_attention(store, day)`` builder from its body.

    Every domain builder repeated the same prologue and epilogue --
    an empty item list, the bound adder, ``return items`` -- around
    one unique core. The body receives ``(store, day, add)`` and
    appends through ``add`` exactly as the hand-written builder did;
    the public name derives from the body: ``_education_attention_body``
    declares ``education_attention``.
    """
    from .attention_common import Item, item_adder

    if not body.__name__.endswith("_attention_body"):
        raise ValueError(f"bad attention declaration: {body.__name__!r}")
    name = body.__name__.removeprefix("_").removesuffix("_body")
    signature = _maker_signature(
        [
            inspect.Parameter("store", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="Store"),
            inspect.Parameter("day", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="date"),
        ],
        return_annotation="list[Item]",
    )

    def attention(*args: Any, **kwargs: Any) -> list[Item]:
        bound = signature.bind(*args, **kwargs)
        items: list[Item] = []
        body(bound.arguments["store"], bound.arguments["day"], item_adder(items))
        return items

    return _finish_maker(attention, name, signature, return_annotation="list[Item]")


def _guarded_update_maker(
    table: str,
    action: str,
    detail: Callable[..., Record],
    body: Callable[..., Any],
    *,
    extra_annotation: str,
    text_max: int | None = None,
) -> Callable[..., Record]:
    """Shared shell for guarded one-row update commands.

    Actor check (plus required-text check when ``text_max`` is set),
    write transaction, row fetch, audited update and detail return
    repeated around a unique guard. ``body(conn, row, row_id[, extra])``
    runs the guard and returns ``(fields, audit_detail)``; the public
    name and parameter names derive from the body function.
    """
    params = list(inspect.signature(body).parameters)
    if not body.__name__.endswith("_body") or len(params) not in (3, 4):
        raise ValueError(f"bad guarded update declaration: {body.__name__!r}")
    name = body.__name__.removeprefix("_").removesuffix("_body")
    id_name = params[2]
    extra_name = params[3] if len(params) == 4 else None
    parameters = [
        inspect.Parameter("store", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="Store"),
        inspect.Parameter("actor", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="str"),
        inspect.Parameter(id_name, inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="int"),
    ]
    if extra_name is not None:
        parameters.append(
            inspect.Parameter(
                extra_name, inspect.Parameter.KEYWORD_ONLY, annotation=extra_annotation
            )
        )
    signature = _maker_signature(parameters)

    def command(*args: Any, **kwargs: Any) -> Record:
        bound = signature.bind(*args, **kwargs)
        store = bound.arguments["store"]
        row_id = bound.arguments[id_name]
        extra = bound.arguments[extra_name] if extra_name is not None else None
        if text_max is not None and extra_name is not None:
            actor, extra = helpers.actor_text(bound.arguments["actor"], extra, extra_name, text_max)
        else:
            actor = helpers.require_actor(bound.arguments["actor"])
        with store.write() as conn:
            row = helpers.get_row(conn, table, row_id)
            if extra_name is None:
                fields, audit_detail = body(conn, row, row_id)
            else:
                fields, audit_detail = body(conn, row, row_id, extra)
            helpers.update_audited(
                conn, actor, table, row_id, action, audit_detail=audit_detail, **fields
            )
            return detail(conn, row_id)

    return _finish_maker(command, name, signature)


def assign_maker(
    table: str, action: str, detail: Callable[..., Record], body: Callable[..., Any]
) -> Callable[..., Record]:
    """Declare an ``assign_*(store, actor, <id>, *, <staff_id>)`` function.

    ``body(conn, row, row_id, staff_id)`` runs the domain guard and
    returns ``(fields, audit_detail)``; see ``_guarded_update_maker``.
    """
    return _guarded_update_maker(table, action, detail, body, extra_annotation="int")


def cancel_maker(
    table: str,
    action: str,
    detail: Callable[..., Record],
    body: Callable[..., Any],
    *,
    text_max: int = 500,
) -> Callable[..., Record]:
    """Declare a ``cancel_*(store, actor, <id>[, *, note])`` function.

    A fourth body parameter is required text validated with the actor
    (``text_max`` its limit) before the transaction opens.
    """
    return _guarded_update_maker(
        table, action, detail, body, extra_annotation="str", text_max=text_max
    )
