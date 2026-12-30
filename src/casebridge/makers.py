"""Declared detail/report/retire makers shared by the domain modules.

Split from :mod:`casebridge.listing` at the maker seam; ``listing``
re-exports these names so domain declarations keep one import site.
"""

import inspect
from collections.abc import Callable
from datetime import date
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
def _maker_signature(parameters: list[inspect.Parameter]) -> inspect.Signature:
    return inspect.Signature(parameters, return_annotation="dict[str, Any]")


def _finish_maker(
    function: Callable[..., Record], name: str, signature: inspect.Signature
) -> Callable[..., Record]:
    frame = inspect.currentframe()
    caller = frame.f_back.f_back if frame is not None and frame.f_back is not None else None
    if caller is not None:
        function.__module__ = str(caller.f_globals.get("__name__", function.__module__))
    function.__name__ = name
    function.__qualname__ = name
    function.__signature__ = signature  # type: ignore[attr-defined]
    function.__annotations__ = {
        parameter.name: parameter.annotation for parameter in signature.parameters.values()
    } | {"return": "Record"}
    return function


def detail_maker(table: str, flags: Callable[..., None], *, id_name: str) -> Callable[..., Record]:
    """Declare a ``*_detail(conn, <id>, *, as_of=None)`` function.

    The row is fetched through :func:`detail_row` (lookup errors and
    the as-of day exactly as the hand-written prologue), then
    ``flags(conn, row, day, row_id)`` derives the domain flags in
    place and the row is returned. The public name derives from the
    flags function: ``_box_flags`` declares ``box_detail``.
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
                "as_of", inspect.Parameter.KEYWORD_ONLY, default=None, annotation="date | None"
            ),
        ]
    )

    def detail(*args: Any, **kwargs: Any) -> Record:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        conn = bound.arguments["conn"]
        row_id = bound.arguments[id_name]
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
