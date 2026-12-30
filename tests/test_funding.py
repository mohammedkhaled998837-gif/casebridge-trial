"""Programmes, grants, budgets, expenses and funding reports."""

import pytest

from casebridge import funding, volunteers
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _programme(clinic, name="Housing Clinic"):
    return funding.add_programme(
        clinic["store"],
        ACTOR,
        name=name,
        issue_area="housing",
        description="Weekly housing advice sessions",
    )


def _grant(clinic, programme_id, amount=1_000_000, **kwargs):
    defaults = {
        "funder": "City Foundation",
        "currency": "EGP",
        "reference": "CF-2026-1",
        "applied_on": "2025-11-01",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
        "reporting_due_on": "2026-07-15",
    }
    defaults.update(kwargs)
    return funding.add_grant(
        clinic["store"], ACTOR, programme_id=programme_id, amount_cents=amount, **defaults
    )


def _active_grant(clinic, programme_id, amount=1_000_000):
    grant = _grant(clinic, programme_id, amount)
    store = clinic["store"]
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    return funding.transition_grant(store, ACTOR, grant["id"], to_status="active")


def test_programme_and_grant_lifecycle(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    with pytest.raises(RuleError, match="already exists"):
        _programme(clinic, name="housing  clinic")
    grant = _grant(clinic, programme["id"])
    assert grant["status"] == "applied"
    with pytest.raises(StateError):
        funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    with pytest.raises(StateError, match="awarded grant"):
        funding.add_expense(
            store,
            ACTOR,
            grant["id"],
            category="staffing",
            amount_cents=100,
            spent_on="2026-02-01",
            description="payroll",
        )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    active = funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    assert active["remaining_cents"] == 1_000_000
    with pytest.raises(RuleError, match="open grant"):
        funding.deactivate_programme(store, ACTOR, programme["id"])


def test_duplicate_reference_and_validation(clinic):
    programme = _programme(clinic)
    _grant(clinic, programme["id"])
    with pytest.raises(RuleError, match="already recorded"):
        _grant(clinic, programme["id"])
    with pytest.raises(ValidationError, match="currency"):
        _grant(clinic, programme["id"], reference="X", currency="dollars")
    with pytest.raises(ValidationError, match="ends_on"):
        _grant(clinic, programme["id"], reference="Y", starts_on="2026-06-01", ends_on="2026-01-01")


def test_budget_lines_cannot_over_allocate(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=100_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=70_000)
    with pytest.raises(RuleError, match="above the grant amount"):
        funding.set_budget_line(
            store, ACTOR, grant["id"], category="travel", allocated_cents=40_000
        )
    detail = funding.set_budget_line(
        store, ACTOR, grant["id"], category="travel", allocated_cents=30_000
    )
    assert detail["allocated_cents"] == 100_000
    assert detail["unallocated_cents"] == 0


def test_expenses_respect_category_and_total(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=100_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=60_000)
    expense = funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=50_000,
        spent_on="2026-03-01",
        description="March payroll",
        approved_by=clinic["supervisor"]["id"],
    )
    with pytest.raises(RuleError, match="category staffing has 10000"):
        funding.add_expense(
            store,
            ACTOR,
            grant["id"],
            category="staffing",
            amount_cents=20_000,
            spent_on="2026-03-15",
            description="overtime",
        )
    with pytest.raises(ValidationError, match="after the grant ends_on"):
        funding.add_expense(
            store,
            ACTOR,
            grant["id"],
            category="travel",
            amount_cents=100,
            spent_on="2027-01-05",
            description="late claim",
        )
    # Voiding frees the category again but keeps the audit row.
    funding.void_expense(store, ACTOR, expense["id"], reason="duplicate entry")
    detail = funding.get_grant(store, grant["id"])
    assert detail["spent_cents"] == 0
    assert len(funding.list_expenses(store, grant["id"], include_voided=True)) == 1
    assert funding.list_expenses(store, grant["id"]) == []
    with pytest.raises(StateError, match="already voided"):
        funding.void_expense(store, ACTOR, expense["id"], reason="again")


def test_budget_line_cannot_drop_below_spent(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=100_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=60_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=50_000,
        spent_on="2026-03-01",
        description="payroll",
    )
    with pytest.raises(RuleError, match="already spent"):
        funding.set_budget_line(
            store, ACTOR, grant["id"], category="staffing", allocated_cents=40_000
        )


def test_funding_report_burn_and_attention(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=120_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=120_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=60_000,
        spent_on="2026-02-01",
        description="Q1 payroll",
    )
    detail = funding.get_grant(store, grant["id"], as_of="2026-04-01")
    assert detail["spent_percent"] == 50.0
    assert detail["burn_cents_per_day"] > 0
    assert detail["projected_exhaustion_on"] is not None
    assert detail["reporting_overdue"] is False
    report = funding.funding_report(
        store, as_of="2026-08-01", overspend_margin_percent=15, ending_within_days=90
    )
    entry = report["programmes"][0]
    assert entry["remaining_cents"] == 60_000
    issues = {a["issue"] for a in report["attention"]}
    assert "reporting overdue" in issues  # due 2026-07-15


def test_volunteer_hours_roll_into_programme(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    vol = volunteers.add_volunteer(store, ACTOR, full_name="Vera Vol", applied_on="2026-01-02")
    for kind in ("induction", "safeguarding", "confidentiality"):
        volunteers.record_training(
            store,
            ACTOR,
            vol["id"],
            kind=kind,
            course=kind,
            completed_on="2026-01-10",
            valid_months=24,
        )
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="screening", on="2026-01-11")
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="training", on="2026-01-11")
    volunteers.transition_volunteer(
        store,
        ACTOR,
        vol["id"],
        to_status="active",
        on="2026-01-12",
        supervisor_id=clinic["supervisor"]["id"],
    )
    volunteers.log_hours(
        store,
        ACTOR,
        vol["id"],
        worked_on="2026-02-01",
        minutes=240,
        activity="housing desk",
        programme_id=programme["id"],
    )
    detail = funding.get_programme(store, programme["id"])
    assert detail["volunteer_minutes"] == 240
    report = volunteers.volunteer_report(store, as_of="2026-02-15", since="2026-02-01")
    assert report["hours_by_programme"][0]["hours"] == 4.0


def test_budget_virement(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=100_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=70_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="travel", allocated_cents=30_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=65_000,
        spent_on="2026-03-01",
        description="payroll",
    )
    with pytest.raises(RuleError, match="unspent"):
        funding.vire_budget(
            store,
            ACTOR,
            grant["id"],
            from_category="staffing",
            to_category="travel",
            amount_cents=10_000,
            reason="underspend",
        )
    detail = funding.vire_budget(
        store,
        ACTOR,
        grant["id"],
        from_category="staffing",
        to_category="materials",
        amount_cents=5_000,
        reason="printing costs",
    )
    lines = {line["category"]: line["allocated_cents"] for line in detail["budget_lines"]}
    assert lines == {"materials": 5_000, "staffing": 65_000, "travel": 30_000}
    assert detail["allocated_cents"] == 100_000


def test_grant_payment_instalments(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=100_000)
    first = funding.schedule_payment(
        store, ACTOR, grant["id"], amount_cents=60_000, due_on="2026-01-15"
    )
    funding.schedule_payment(store, ACTOR, grant["id"], amount_cents=40_000, due_on="2026-07-15")
    with pytest.raises(RuleError, match="above the grant amount"):
        funding.schedule_payment(store, ACTOR, grant["id"], amount_cents=1, due_on="2026-08-01")
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=100_000)
    funding.receive_payment(store, ACTOR, first["id"], received_on="2026-01-20")
    with pytest.raises(StateError, match="already received"):
        funding.receive_payment(store, ACTOR, first["id"], received_on="2026-01-21")
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=25_000,
        spent_on="2026-02-01",
        description="payroll",
    )
    detail = funding.get_grant(store, grant["id"], as_of="2026-08-01")
    assert detail["payments_received_cents"] == 60_000
    assert detail["payments_outstanding_cents"] == 40_000
    assert detail["payments_overdue"] == 1
    assert detail["cash_position_cents"] == 35_000
    payments = funding.list_payments(store, grant["id"], as_of="2026-08-01")
    assert [p["overdue"] for p in payments] == [False, True]
    report = funding.funding_report(
        store, as_of="2026-08-01", overspend_margin_percent=15, ending_within_days=90
    )
    assert "instalment overdue" in {a["issue"] for a in report["attention"]}


def test_update_programme(clinic):
    programme = _programme(clinic)
    updated = funding.update_programme(
        clinic["store"], ACTOR, programme["id"], description="Evening sessions"
    )
    assert updated["description"] == "Evening sessions"
    assert updated["issue_area"] == "housing"


def test_funding_report_thresholds_are_clinic_choice_never_invented(clinic):
    import inspect

    from casebridge.funding_report import funding_report as raw_report

    for fn in (funding.funding_report, raw_report):
        params = inspect.signature(fn).parameters
        assert params["overspend_margin_percent"].default is inspect.Parameter.empty
        assert params["ending_within_days"].default is inspect.Parameter.empty
    store = clinic["store"]
    programme = _programme(clinic)
    grant = _active_grant(clinic, programme["id"], amount=120_000)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=120_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=60_000,
        spent_on="2026-02-01",
        description="Q1 payroll",
    )
    # 2026-04-01: spent 50%, period elapsed ~24.7%, ends in 274 days.
    strict = funding.funding_report(
        store, as_of="2026-04-01", overspend_margin_percent=10, ending_within_days=30
    )
    assert "spending ahead of period" in {a["issue"] for a in strict["attention"]}
    lax = funding.funding_report(
        store, as_of="2026-04-01", overspend_margin_percent=30, ending_within_days=300
    )
    issues = {a["issue"] for a in lax["attention"]}
    assert "spending ahead of period" not in issues
    assert "ends within 300 days" in issues
    with pytest.raises(ValidationError, match="overspend_margin_percent"):
        funding.funding_report(
            store, as_of="2026-04-01", overspend_margin_percent=-1, ending_within_days=30
        )
    with pytest.raises(ValidationError, match="ending_within_days"):
        funding.funding_report(
            store, as_of="2026-04-01", overspend_margin_percent=10, ending_within_days=-1
        )


def test_programme_totals_never_mix_currencies(clinic):
    store = clinic["store"]
    programme = _programme(clinic)
    for currency, reference, spent in (("EGP", "EG-1", 3_000), ("USD", "US-1", 4_000)):
        grant = _grant(
            clinic, programme["id"], amount=10_000, currency=currency, reference=reference
        )
        funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
        funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
        funding.set_budget_line(
            store, ACTOR, grant["id"], category="staffing", allocated_cents=10_000
        )
        funding.add_expense(
            store,
            ACTOR,
            grant["id"],
            category="staffing",
            amount_cents=spent,
            spent_on="2026-02-01",
            description="payroll",
        )
    detail = funding.get_programme(store, programme["id"])
    assert detail["currencies_mixed"] is True
    assert detail["awarded_by_currency"] == {"EGP": 10_000, "USD": 10_000}
    assert detail["spent_by_currency"] == {"EGP": 3_000, "USD": 4_000}
    assert detail["remaining_by_currency"] == {"EGP": 7_000, "USD": 6_000}
    assert detail["awarded_cents"] is None
    assert detail["spent_cents"] is None
    assert detail["remaining_cents"] is None
    report = funding.funding_report(
        store, as_of="2026-08-01", overspend_margin_percent=15, ending_within_days=90
    )
    entry = report["programmes"][0]
    assert entry["awarded_by_currency"] == {"EGP": 10_000, "USD": 10_000}
    assert entry["spent_by_currency"] == {"EGP": 3_000, "USD": 4_000}
    assert entry["remaining_by_currency"] == {"EGP": 7_000, "USD": 6_000}
    assert entry["awarded_cents"] is None
    assert entry["spent_cents"] is None
    assert entry["remaining_cents"] is None
