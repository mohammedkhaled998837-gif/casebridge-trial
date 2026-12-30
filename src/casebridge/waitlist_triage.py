"""Waitlist triage ranking: clinic-weighted, explainable scores.

Ranking is urgency points plus aging points for every day waited,
so a low-urgency intake is never starved forever by newer
emergencies, and staff can explain exactly why one person was
offered a place before another. Split out of ``waitlist`` so the
ranking rules and the queue operations each stay readable;
``waitlist`` re-exports ``triage_score`` for existing callers.
Scores order offers only; they do not assess merits or
eligibility, which remain staff decisions.

The clinic's ten ranking weights are declared once below. Every
waitlist operation used to repeat the same ten parameters in its
signature and again in its validation call; operations now take
the weights as one mapping, and :func:`weighted` restores the
exact public signature (parameter names, order, keyword-only
markers and annotations) so callers and CLI derivation see the
original contract.
"""

import inspect
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from . import helpers, validation
from .entries import Conn, Record

# (public parameter, validated key, minimum, maximum), in the order
# the hand-written signatures and validation calls declared them.
_WEIGHT_FIELDS = (
    ("aging_points_per_day", "aging_points_per_day", 0, 1000),
    ("aging_cap_days", "aging_cap_days", 0, 3650),
    ("eligibility_within_points", "within", -1000, 1000),
    ("eligibility_borderline_points", "borderline", -1000, 1000),
    ("eligibility_over_points", "over", -1000, 1000),
    ("eligibility_unassessed_points", "unassessed", -1000, 1000),
    ("urgency_low_points", "urgency_low", -1000, 1000),
    ("urgency_normal_points", "urgency_normal", -1000, 1000),
    ("urgency_high_points", "urgency_high", -1000, 1000),
    ("urgency_emergency_points", "urgency_emergency", -1000, 1000),
)

#: The public weight parameter names, in declaration order.
WEIGHT_PARAMETERS = tuple(field for field, _key, _low, _high in _WEIGHT_FIELDS)


def _weights(values: Mapping[str, int]) -> dict[str, int]:
    """Validate the clinic's own ranking weights; none is assumed."""
    return {
        key: validation.require_int(values[field], field, minimum=low, maximum=high)
        for field, key, low, high in _WEIGHT_FIELDS
    }


def weighted(function: Callable[..., Any]) -> Callable[..., Any]:
    """Declare a waitlist operation with the ten weight parameters.

    The internal function takes one ``weights`` mapping where the
    public signature carries the ten named weights; binding,
    defaults and validation order stay exactly as the hand-written
    signatures behaved, because the mapping is only validated
    inside the operation, after its earlier checks.
    """
    parameters: list[inspect.Parameter] = []
    for parameter in inspect.signature(function).parameters.values():
        if parameter.name != "weights":
            parameters.append(parameter)
            continue
        parameters.extend(
            inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, annotation=int)
            for name in WEIGHT_PARAMETERS
        )
    signature = inspect.Signature(
        parameters, return_annotation=inspect.signature(function).return_annotation
    )

    def operation(*args: Any, **kwargs: Any) -> Any:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        values = dict(bound.arguments)
        weights = {name: values.pop(name) for name in WEIGHT_PARAMETERS}
        return function(weights=weights, **values)

    operation.__name__ = function.__name__.removeprefix("_")
    operation.__qualname__ = operation.__name__
    operation.__doc__ = function.__doc__
    operation.__module__ = function.__module__
    operation.__signature__ = signature  # type: ignore[attr-defined]
    operation.__annotations__ = {
        parameter.name: parameter.annotation for parameter in signature.parameters.values()
    } | {"return": signature.return_annotation}
    return operation


def _score(
    urgency: str, eligibility: str, enqueued_on: date, as_of: date, weights: dict[str, int]
) -> Record:
    """Explainable ranking score from already-validated weights."""
    waited = max(0, (as_of - enqueued_on).days)
    urgency_points = weights[f"urgency_{urgency}"]
    aging_points = min(waited, weights["aging_cap_days"]) * weights["aging_points_per_day"]
    eligibility_points = weights.get(eligibility, weights["unassessed"])
    return {
        "score": urgency_points + aging_points + eligibility_points,
        "urgency_points": urgency_points,
        "aging_points": aging_points,
        "eligibility_points": eligibility_points,
        "days_waited": waited,
    }


def _triage_score(
    *, urgency: str, eligibility: str, enqueued_on: date, as_of: date, weights: Mapping[str, int]
) -> Record:
    """Explainable ranking score from the clinic's stated weights."""
    return _score(urgency, eligibility, enqueued_on, as_of, _weights(weights))


triage_score = weighted(_triage_score)


def _entry_detail(conn: Conn, entry_id: int, as_of: date, weights: dict[str, int]) -> Record:
    entry = helpers.row_dict(helpers.get_row(conn, "waitlist_entries", entry_id))
    intake = helpers.get_row(conn, "intakes", entry["intake_id"])
    person = helpers.get_row(conn, "persons", intake["person_id"])
    entry["person_name"] = person["full_name"]
    entry["person_language"] = person["language"]
    entry["issue_area"] = intake["issue_area"]
    entry["urgency"] = intake["urgency"]
    entry["eligibility"] = intake["eligibility"]
    entry["conflict_status"] = intake["conflict_status"]
    entry["intake_status"] = intake["status"]
    entry.update(
        _score(
            intake["urgency"],
            intake["eligibility"],
            date.fromisoformat(entry["enqueued_on"]),
            as_of,
            weights,
        )
    )
    return entry
