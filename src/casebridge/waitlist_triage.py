"""Waitlist triage ranking: clinic-weighted, explainable scores.

Ranking is urgency points plus aging points for every day waited,
so a low-urgency intake is never starved forever by newer
emergencies, and staff can explain exactly why one person was
offered a place before another. Split out of ``waitlist`` so the
ranking rules and the queue operations each stay readable;
``waitlist`` re-exports ``triage_score`` for existing callers.
Scores order offers only; they do not assess merits or
eligibility, which remain staff decisions.
"""

from datetime import date

from . import helpers, validation
from .entries import Conn, Record


def _weights(
    aging_points_per_day: int,
    aging_cap_days: int,
    eligibility_within_points: int,
    eligibility_borderline_points: int,
    eligibility_over_points: int,
    eligibility_unassessed_points: int,
    urgency_low_points: int,
    urgency_normal_points: int,
    urgency_high_points: int,
    urgency_emergency_points: int,
) -> dict[str, int]:
    """Validate the clinic's own ranking weights; none is assumed."""
    return {
        "aging_points_per_day": validation.require_int(
            aging_points_per_day, "aging_points_per_day", minimum=0, maximum=1000
        ),
        "aging_cap_days": validation.require_int(
            aging_cap_days, "aging_cap_days", minimum=0, maximum=3650
        ),
        "within": validation.require_int(
            eligibility_within_points, "eligibility_within_points", minimum=-1000, maximum=1000
        ),
        "borderline": validation.require_int(
            eligibility_borderline_points,
            "eligibility_borderline_points",
            minimum=-1000,
            maximum=1000,
        ),
        "over": validation.require_int(
            eligibility_over_points, "eligibility_over_points", minimum=-1000, maximum=1000
        ),
        "unassessed": validation.require_int(
            eligibility_unassessed_points,
            "eligibility_unassessed_points",
            minimum=-1000,
            maximum=1000,
        ),
        "urgency_low": validation.require_int(
            urgency_low_points, "urgency_low_points", minimum=-1000, maximum=1000
        ),
        "urgency_normal": validation.require_int(
            urgency_normal_points, "urgency_normal_points", minimum=-1000, maximum=1000
        ),
        "urgency_high": validation.require_int(
            urgency_high_points, "urgency_high_points", minimum=-1000, maximum=1000
        ),
        "urgency_emergency": validation.require_int(
            urgency_emergency_points, "urgency_emergency_points", minimum=-1000, maximum=1000
        ),
    }


def triage_score(
    *,
    urgency: str,
    eligibility: str,
    enqueued_on: date,
    as_of: date,
    aging_points_per_day: int,
    aging_cap_days: int,
    eligibility_within_points: int,
    eligibility_borderline_points: int,
    eligibility_over_points: int,
    eligibility_unassessed_points: int,
    urgency_low_points: int,
    urgency_normal_points: int,
    urgency_high_points: int,
    urgency_emergency_points: int,
) -> Record:
    """Explainable ranking score from the clinic's stated weights."""
    w = _weights(
        aging_points_per_day,
        aging_cap_days,
        eligibility_within_points,
        eligibility_borderline_points,
        eligibility_over_points,
        eligibility_unassessed_points,
        urgency_low_points,
        urgency_normal_points,
        urgency_high_points,
        urgency_emergency_points,
    )
    waited = max(0, (as_of - enqueued_on).days)
    urgency_points = w[f"urgency_{urgency}"]
    aging_points = min(waited, w["aging_cap_days"]) * w["aging_points_per_day"]
    eligibility_points = w.get(eligibility, w["unassessed"])
    return {
        "score": urgency_points + aging_points + eligibility_points,
        "urgency_points": urgency_points,
        "aging_points": aging_points,
        "eligibility_points": eligibility_points,
        "days_waited": waited,
    }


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
        triage_score(
            urgency=intake["urgency"],
            eligibility=intake["eligibility"],
            enqueued_on=date.fromisoformat(entry["enqueued_on"]),
            as_of=as_of,
            aging_points_per_day=weights["aging_points_per_day"],
            aging_cap_days=weights["aging_cap_days"],
            eligibility_within_points=weights["within"],
            eligibility_borderline_points=weights["borderline"],
            eligibility_over_points=weights["over"],
            eligibility_unassessed_points=weights["unassessed"],
            urgency_low_points=weights["urgency_low"],
            urgency_normal_points=weights["urgency_normal"],
            urgency_high_points=weights["urgency_high"],
            urgency_emergency_points=weights["urgency_emergency"],
        )
    )
    return entry
