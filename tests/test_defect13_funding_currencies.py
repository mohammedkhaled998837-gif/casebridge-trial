"""report-funding in plain text must show every currency, not blanks.

With grants in two currencies there is no single combined total, so
the combined *_cents fields are None; the per-currency totals are the
only money figures and the text rendering must not drop them.
"""

from casebridge import funding
from casebridge.cli import main
from tests.conftest import ACTOR


def _active_grant(store, programme_id, currency, reference, spent_cents):
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme_id,
        funder=f"Funder {currency}",
        amount_cents=10_000,
        currency=currency,
        reference=reference,
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=10_000)
    if spent_cents:
        funding.add_expense(
            store,
            ACTOR,
            grant["id"],
            category="staffing",
            amount_cents=spent_cents,
            spent_on="2026-02-01",
            description="payroll",
        )
    return grant


def test_report_funding_text_shows_each_currency(clinic, capsys):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    _active_grant(store, programme["id"], "EGP", "EG-1", 3_000)
    _active_grant(store, programme["id"], "USD", "US-1", 0)

    code = main(
        [
            "--db",
            str(store.path),
            "--actor",
            "Sue Park",
            "report-funding",
            "--as-of",
            "2026-08-01",
            "--overspend-margin-percent",
            "15",
            "--ending-within-days",
            "90",
        ]
    )
    assert code == 0
    text = capsys.readouterr().out
    # Hand-checked: EGP 10000 awarded, 3000 spent, 7000 left;
    # USD 10000 awarded, nothing spent yet, 10000 left.
    assert "awarded_by_currency=EGP:10000,USD:10000" in text
    assert "spent_by_currency=EGP:3000,USD:0" in text
    assert "remaining_by_currency=EGP:7000,USD:10000" in text
