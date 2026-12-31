"""Schema v4 transfer: round-trip and pre-v4 bundle import."""

import copy

from casebridge import feedback, funding, matters, retention, transfer, volunteers
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter


def _seed_volunteers_funding(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=100_000,
        currency="EGP",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=60_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=10_000,
        spent_on="2026-02-01",
        description="payroll",
    )
    vol = volunteers.add_volunteer(store, ACTOR, full_name="Vera Vol", applied_on="2026-01-02")
    volunteers.record_training(
        store,
        ACTOR,
        vol["id"],
        kind="induction",
        course="Welcome",
        completed_on="2026-01-10",
        valid_months=24,
    )
    survey = feedback.create_survey(
        store, ACTOR, title="Spring", programme_id=programme["id"], opens_on="2026-03-01"
    )
    feedback.transition_survey(store, ACTOR, survey["id"], to_status="open", on="2026-03-01")
    form_code = "form-9"
    feedback.add_response(
        store, ACTOR, survey["id"], submitted_on="2026-03-05", overall=5, token=form_code
    )
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="done",
        force_reason="settled",
        outcome_code="advice_only",
    )
    retention.seed_default_policies(store, ACTOR)
    retention.generate_schedule(store, ACTOR)
    return programme


def test_v4_round_trip(clinic, tmp_path):
    _seed_volunteers_funding(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ("programmes", "volunteers", "grants", "feedback_responses", "retention_items"):
        assert bundle["tables"][table], table
    target = Store(tmp_path / "imported.db")
    try:
        result = transfer.import_bundle(target, ACTOR, copy.deepcopy(bundle))
        assert result["counts"]["volunteers"] == 1
        assert result["counts"]["grant_expenses"] == 1
        assert funding.list_programmes(target)[0]["spent_cents"] == 10_000
        assert volunteers.list_volunteers(target)[0]["full_name"] == "Vera Vol"
        assert retention.list_items(target, record_type="matter")
    finally:
        target.close()


def test_v3_bundle_still_imports(clinic, tmp_path):
    _seed_volunteers_funding(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 3
    for table in (
        "programmes",
        "volunteers",
        "volunteer_trainings",
        "volunteer_supervisions",
        "volunteer_hours",
        "grants",
        "grant_budgets",
        "grant_expenses",
        "feedback_surveys",
        "feedback_responses",
        "retention_policies",
        "retention_items",
    ):
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["counts"]["programmes"] == 0
        assert result["counts"]["matters"] == 1
    finally:
        target.close()


def test_v4_bundle_imports_into_v5(clinic, tmp_path):
    _seed_volunteers_funding(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 4
    del bundle["tables"]["grant_payments"]
    target = Store(tmp_path / "v4.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["counts"]["grant_payments"] == 0
        assert result["counts"]["grants"] == 1
    finally:
        target.close()
