"""Funding report volunteer hours as of a past day.

Hand calculation: 120 minutes worked 2026-03-10 is 2.0 hours, and
180 minutes worked 2026-04-10 is 3.0 hours. A report as of
2026-03-31 must read 2.0 hours; the April hours had not happened
yet and must not rewrite March. As of 2026-04-30 it reads
2.0 + 3.0 = 5.0 hours.
"""

from casebridge import funding, volunteers
from tests.conftest import ACTOR


def test_funding_report_volunteer_hours_keep_earlier_month(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    volunteer = volunteers.add_volunteer(
        store, ACTOR, full_name="Vol One", applied_on="2026-01-05", status="active"
    )
    volunteers.log_hours(
        store,
        ACTOR,
        volunteer["id"],
        worked_on="2026-03-10",
        minutes=120,
        activity="intake",
        programme_id=programme["id"],
    )
    volunteers.log_hours(
        store,
        ACTOR,
        volunteer["id"],
        worked_on="2026-04-10",
        minutes=180,
        activity="intake",
        programme_id=programme["id"],
    )

    march = funding.funding_report(
        store, as_of="2026-03-31", overspend_margin_percent=None, ending_within_days=30
    )
    assert march["programmes"][0]["volunteer_hours"] == 2.0

    april = funding.funding_report(
        store, as_of="2026-04-30", overspend_margin_percent=None, ending_within_days=30
    )
    assert april["programmes"][0]["volunteer_hours"] == 5.0
