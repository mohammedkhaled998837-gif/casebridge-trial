"""Per-programme funding posture report.

The overspend margin and the ending-soon window are the clinic's
own policy choices with no external source, so both are required
explicitly and never invented. ``overspend_margin_percent=None``
means "not assessed" (the attention scan has no clinic margin on
file); it never silently becomes a number.
"""

import math
from datetime import date

from . import helpers, history, validation
from .entries import Record
from .errors import ValidationError
from .funding import list_grants
from .programmes import list_programmes
from .store import Store


def funding_report(
    store: Store,
    *,
    as_of: object = None,
    overspend_margin_percent: float | None,
    ending_within_days: int,
) -> Record:
    """Per-programme funding posture with attention flags."""
    if overspend_margin_percent is not None and (
        isinstance(overspend_margin_percent, bool)
        or not isinstance(overspend_margin_percent, (int, float))
        or not math.isfinite(overspend_margin_percent)
        or overspend_margin_percent < 0
    ):
        raise ValidationError(
            "overspend_margin_percent is your clinic's choice and must be "
            "a number of at least 0; the program does not invent it"
        )
    ending_within_days = validation.require_int(
        ending_within_days, "ending_within_days", minimum=0, maximum=3650
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    programmes = []
    for programme in list_programmes(store, include_inactive=True):
        grants = list_grants(store, programme_id=int(programme["id"]), as_of=day)
        history.restore(store.conn, "programmes", programme, day)
        live = [g for g in grants if g["status"] in ("awarded", "active")]
        # All programme totals use the same dated grants, including the
        # set of currencies and the number of grants in each state.
        spent_by_currency: dict[str, int] = {}
        awarded_by_currency: dict[str, int] = {}
        for grant in grants:
            currency = grant["currency"]
            spent_by_currency.setdefault(currency, 0)
            awarded_by_currency.setdefault(currency, 0)
            spent_by_currency[currency] += int(grant["spent_cents"])
            if grant["status"] in ("awarded", "active", "closed"):
                awarded_by_currency[currency] += int(grant["amount_cents"])
        mixed = len(spent_by_currency) > 1
        spent_cents = None if mixed else sum(spent_by_currency.values())
        remaining_by_currency = {
            currency: awarded_by_currency[currency] - cents
            for currency, cents in spent_by_currency.items()
        }
        # Volunteer hours are bounded by the report day too: hours
        # worked in April had not happened in a March report, so the
        # all-time programme total must not rewrite that month.
        volunteer_minutes = helpers.sum_rows(
            store.conn,
            "minutes",
            "volunteer_hours WHERE programme_id = ? AND worked_on <= ?",
            (int(programme["id"]), day.isoformat()),
        )
        if not grants and not volunteer_minutes and programme["created_at"][:10] > day.isoformat():
            continue
        programmes.append(
            {
                "programme_id": programme["id"],
                "name": programme["name"],
                "active": helpers.row_bool(programme, "active"),
                "issue_area": programme["issue_area"],
                "grants_by_status": helpers.group_entries(grants, "status"),
                "awarded_cents": None if mixed else sum(awarded_by_currency.values()),
                "awarded_by_currency": awarded_by_currency,
                "currencies_mixed": mixed,
                "spent_cents": spent_cents,
                "spent_by_currency": spent_by_currency,
                "remaining_cents": None if mixed else sum(remaining_by_currency.values()),
                "remaining_by_currency": remaining_by_currency,
                "volunteer_hours": round(volunteer_minutes / 60, 2),
                "grants": [
                    {
                        "id": g["id"],
                        "funder": g["funder"],
                        "currency": g["currency"],
                        "status": g["status"],
                        "amount_cents": g["amount_cents"],
                        "spent_cents": g["spent_cents"],
                        "remaining_cents": g["remaining_cents"],
                        "spent_percent": g["spent_percent"],
                        "period_elapsed_percent": g.get("period_elapsed_percent"),
                        "ends_on": g["ends_on"],
                        "days_remaining": g["days_remaining"],
                        "projected_exhaustion_on": g["projected_exhaustion_on"],
                        "reporting_overdue": g["reporting_overdue"],
                        "payments_received_cents": g["payments_received_cents"],
                        "payments_overdue": g["payments_overdue"],
                        "cash_position_cents": g["cash_position_cents"],
                        "overspend_risk": (
                            None
                            if overspend_margin_percent is None
                            else bool(
                                g["spent_percent"] is not None
                                and g.get("period_elapsed_percent") is not None
                                and g["spent_percent"]
                                > g["period_elapsed_percent"] + overspend_margin_percent
                            )
                        ),
                    }
                    for g in grants
                ],
                "live_grants": len(live),
            }
        )
    attention = [
        {"programme": p["name"], "grant_id": g["id"], "funder": g["funder"], "issue": issue}
        for p in programmes
        for g in p["grants"]
        for issue in (["reporting overdue"] if g["reporting_overdue"] else [])
        + (["spending ahead of period"] if g["overspend_risk"] else [])
        + (["instalment overdue"] if g["payments_overdue"] else [])
        + (
            [f"ends within {ending_within_days} days"]
            if g["status"] == "active"
            and g["days_remaining"] is not None
            and 0 <= g["days_remaining"] <= ending_within_days
            else []
        )
    ]
    return {
        "as_of": day.isoformat(),
        "overspend_margin_percent": overspend_margin_percent,
        "ending_within_days": ending_within_days,
        "programmes": programmes,
        "attention": attention,
    }
