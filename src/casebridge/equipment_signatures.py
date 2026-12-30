"""Original public signatures for equipment lifecycle functions.

Bound functions (equipment_engine.bind) are generic closures; these
signatures restore the parameter names, keyword-only markers,
defaults and annotations the hand-written domain functions had, so
inspect.signature and help() show the original contract; the bound
closures enforce that contract, including the positional-or-keyword
item id, in equipment_engine. Parameter order follows the spec's
declared add/event argument orders, so earlier rounds (26-28) keep
their hand-written shapes too.
"""

import inspect
from typing import Any

from .equipment_common import EquipmentSpec


def _param(
    name: str,
    annotation: str,
    default: Any = inspect.Parameter.empty,
    *,
    keyword_only: bool = False,
) -> inspect.Parameter:
    kind = (
        inspect.Parameter.KEYWORD_ONLY if keyword_only else inspect.Parameter.POSITIONAL_OR_KEYWORD
    )
    return inspect.Parameter(name, kind, default=default, annotation=annotation)


def _add_params(spec: EquipmentSpec) -> list[inspect.Parameter]:
    params = [
        _param("store", "Store"),
        _param("actor", "str"),
        _param("code", "str", keyword_only=True),
    ]
    for group in spec.add_order:
        if group == "premises":
            params.append(_param("premises_id", "int | None", None, keyword_only=True))
        elif group == "location":
            params.append(_param("location_detail", "str", "", keyword_only=True))
        elif group == "text":
            params.extend(
                _param(name, "str", default, keyword_only=True)
                for name, default in spec.text_fields
            )
        elif group == "fields":
            for field, default in spec.fields:
                if field in spec.required_fields:
                    params.append(_param(field, "int", keyword_only=True))
                elif field in spec.add_raw_fields:
                    params.append(_param(field, "int | None", None, keyword_only=True))
                else:
                    params.append(_param(field, "int", default, keyword_only=True))
        elif group == "dates":
            params.extend(
                _param(field, "object", None, keyword_only=True) for field in spec.date_fields
            )
        elif group == "interval":
            params.append(_param(spec.interval_field, "int", spec.interval, keyword_only=True))
        elif group == "last":
            params.append(_param(spec.last_field, "object", None, keyword_only=True))
    params.append(_param("note", "str", "", keyword_only=True))
    return params


def _record_params(spec: EquipmentSpec) -> list[inspect.Parameter]:
    params = [_param("store", "Store"), _param("actor", "str"), _param(spec.id_arg, "int")]
    for group in spec.event_arg_order:
        if group == "by":
            params.append(_param(spec.by_field, "int", keyword_only=True))
        elif group == "outcome":
            if spec.has_outcome:
                params.append(_param(spec.outcome_field, "str", keyword_only=True))
        elif group == "on":
            params.append(_param(spec.on_field, "object", None, keyword_only=True))
        elif group == "metrics":
            for metric, default in spec.metrics:
                if metric in spec.required_metrics:
                    params.append(_param(metric, "int", keyword_only=True))
                else:
                    params.append(_param(metric, "int", default, keyword_only=True))
        elif group == "flags":
            params.extend(
                _param(column, "bool", invert, keyword_only=True)
                for _cli, column, invert in spec.flag_table
            )
    params.append(_param(spec.detail_field, "str", "", keyword_only=True))
    params.append(_param("note", "str", "", keyword_only=True))
    return params


def signatures(spec: EquipmentSpec) -> dict[str, inspect.Signature]:
    """The original public signatures, derived from the spec."""
    detail_params = [_param("conn", "sqlite3.Connection"), _param(spec.id_arg, "int")]
    if spec.detail_as_of:
        detail_params.append(_param("as_of", "date | None", None, keyword_only=True))
    list_params = [
        _param("store", "Store"),
        _param("status", "str | None", None, keyword_only=True),
        *(_param(name, "str | None", None, keyword_only=True) for name in spec.list_filters),
    ]
    if spec.list_as_of:
        list_params.append(_param("as_of", "object", None, keyword_only=True))
    report_params = [_param("store", "Store"), _param("as_of", "object", None, keyword_only=True)]
    if spec.report_due_arg:
        report_params.append(
            _param(spec.report_due_arg, "int", spec.report_due_default, keyword_only=True)
        )
    return {
        spec.detail_name: inspect.Signature(detail_params, return_annotation="dict[str, Any]"),
        spec.functions[0]: inspect.Signature(_add_params(spec), return_annotation="dict[str, Any]"),
        spec.record_fn: inspect.Signature(_record_params(spec), return_annotation="dict[str, Any]"),
        spec.functions[1]: inspect.Signature(
            [
                _param("store", "Store"),
                _param("actor", "str"),
                _param(spec.id_arg, "int"),
                _param("note", "str", keyword_only=True),
            ],
            return_annotation="dict[str, Any]",
        ),
        spec.functions[2]: inspect.Signature(list_params, return_annotation="list[dict[str, Any]]"),
        spec.list_events_fn: inspect.Signature(
            [_param("store", "Store"), _param(spec.id_arg, "int", keyword_only=True)],
            return_annotation="list[dict[str, Any]]",
        ),
        spec.functions[3]: inspect.Signature(report_params, return_annotation="dict[str, Any]"),
    }
