"""Q-b: a period report must not reach days that have not happened yet."""

from casebridge import funding
from tests.conftest import ACTOR


def test_funding_report_as_of_excludes_later_expenses(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Probe Programme")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="Funder",
        amount_cents=100_000,
        currency="EGP",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.set_budget_line(store, ACTOR, grant["id"], category="ops", allocated_cents=100_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="ops",
        amount_cents=10_000,
        spent_on="2026-06-15",
        description="june",
    )
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="ops",
        amount_cents=20_000,
        spent_on="2026-12-15",
        description="december",
    )
    report = funding.funding_report(
        store, as_of="2026-06-30", overspend_margin_percent=10, ending_within_days=30
    )
    row = report["programmes"][0]
    # Hand check at 30 June: only the June 100.00 has happened.
    assert row["spent_cents"] == 10_000
    assert row["remaining_cents"] == 90_000
    assert row["grants"][0]["spent_cents"] == 10_000
