"""Funder reporting packs: readiness gates, figures, queries."""

import pytest

from casebridge import funder_figures, funder_packs, funding
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, assert_private_file_mode, make_matter


def _active_grant(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        reference="CF-2026-1",
        amount_cents=1_000_000,
        currency="EGP",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    return funding.transition_grant(store, ACTOR, grant["id"], to_status="active")


def _pack(clinic, grant):
    return funder_packs.create_pack(
        clinic["store"],
        ACTOR,
        grant_id=grant["id"],
        title="Q1 report",
        period_start="2026-01-01",
        period_end="2026-03-31",
        due_on="2026-04-15",
        prepared_by_staff_id=clinic["attorney"]["id"],
    )


def _ready_pack(clinic, grant):
    store = clinic["store"]
    pack = _pack(clinic, grant)
    for req in funder_packs.list_requirements(store, pack_id=pack["id"]):
        funder_packs.transition_requirement(
            store, ACTOR, req["id"], to_status="ready", evidence_ref=f"docs/{req['kind']}.pdf"
        )
    funder_figures.collect_figures(store, ACTOR, pack["id"])
    figure = funder_figures.list_figures(store, pack_id=pack["id"])[0]
    funder_figures.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="in_review")
    return pack


def test_pack_defaults_and_requirement_rules(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    pack = _pack(clinic, grant)
    requirements = funder_packs.list_requirements(store, pack_id=pack["id"])
    assert [r["kind"] for r in requirements] == ["narrative", "financial", "outputs", "outcomes"]
    with pytest.raises(RuleError, match="evidence"):
        funder_packs.transition_requirement(store, ACTOR, requirements[0]["id"], to_status="ready")
    with pytest.raises(RuleError, match="reason"):
        funder_packs.transition_requirement(store, ACTOR, requirements[0]["id"], to_status="waived")
    waived = funder_packs.transition_requirement(
        store,
        ACTOR,
        requirements[0]["id"],
        to_status="waived",
        waived_reason="funder confirmed not needed this quarter",
    )
    assert waived["status"] == "waived"
    extra = funder_packs.add_requirement(
        store, ACTOR, pack_id=pack["id"], kind="equality", title="Equality appendix", required=False
    )
    assert extra["required"] == 0
    detail = funder_packs.pack_detail(store, pack["id"])
    assert detail["funder"] == "City Foundation"
    assert detail["required_total"] == 4
    assert detail["required_ready"] == 1
    assert detail["ready_to_submit"] is False


def test_collect_figures_from_live_data(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=100_000)
    make_matter(clinic)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=25000,
        spent_on="2026-02-01",
        description="payroll",
    )
    pack = _pack(clinic, grant)
    result = funder_figures.collect_figures(store, ACTOR, pack["id"])
    assert "intakes_received" in result["collected"]
    figures = {f["key"]: f for f in funder_figures.list_figures(store, pack_id=pack["id"])}
    assert figures["intakes_received"]["value"] == 1
    assert figures["matters_opened"]["value"] == 1
    assert figures["grant_spend_cents"]["value"] == 25000
    assert figures["grant_spend_cents"]["unit"] == "cents"
    # Verified figures survive a recollect untouched.
    funder_figures.verify_figure(
        store,
        ACTOR,
        figures["intakes_received"]["id"],
        verified_by_staff_id=clinic["supervisor"]["id"],
    )
    make_matter(clinic, name="Second Person")
    again = funder_figures.collect_figures(store, ACTOR, pack["id"])
    assert again["skipped_verified"] == ["intakes_received"]
    figures2 = {f["key"]: f for f in funder_figures.list_figures(store, pack_id=pack["id"])}
    assert figures2["intakes_received"]["value"] == 1
    assert figures2["matters_opened"]["value"] == 2


def test_figure_verification_independence_and_edit_clears(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    pack = _pack(clinic, grant)
    figure = funder_figures.set_figure(
        store, ACTOR, pack_id=pack["id"], key="households", label="Households", value=12
    )
    with pytest.raises(RuleError, match="preparer cannot verify"):
        funder_figures.verify_figure(
            store, ACTOR, figure["id"], verified_by_staff_id=clinic["attorney"]["id"]
        )
    verified = funder_figures.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    assert verified["verified_on"] is not None
    edited = funder_figures.set_figure(
        store, ACTOR, pack_id=pack["id"], key="households", label="Households", value=13
    )
    assert edited["verified_by_staff_id"] is None


def test_submission_gate_queries_and_acceptance(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    pack = _pack(clinic, grant)
    funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="in_review")
    with pytest.raises(RuleError, match="not ready"):
        funder_packs.transition_pack(
            store, ACTOR, pack["id"], to_status="submitted", submitted_ref="CF-Q1"
        )
    # Finish readiness on this same pack.
    for req in funder_packs.list_requirements(store, pack_id=pack["id"]):
        funder_packs.transition_requirement(
            store, ACTOR, req["id"], to_status="ready", evidence_ref="docs/x.pdf"
        )
    funder_figures.collect_figures(store, ACTOR, pack["id"])
    figure = funder_figures.list_figures(store, pack_id=pack["id"])[0]
    funder_figures.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(RuleError, match="submitted_ref"):
        funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="submitted")
    submitted = funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="submitted", on="2026-04-20", submitted_ref="CF-Q1"
    )
    assert submitted["submission_count"] == 1
    listed = funder_packs.list_packs(store, as_of="2026-04-21")
    assert listed[0]["submitted_late"] is True
    query = funder_figures.add_query(
        store,
        ACTOR,
        pack_id=pack["id"],
        question="Explain underspend",
        raised_on="2026-04-22",
        due_on="2026-04-29",
    )
    with pytest.raises(RuleError, match="open funder"):
        funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="accepted")
    with pytest.raises(RuleError, match="response"):
        funder_figures.transition_query(store, ACTOR, query["id"], to_status="responded")
    funder_figures.transition_query(
        store, ACTOR, query["id"], to_status="responded", response="Vacancy in February."
    )
    accepted = funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="accepted", on="2026-05-01"
    )
    assert accepted["accepted_on"] == "2026-05-01"
    with pytest.raises(StateError):
        funder_figures.set_figure(store, ACTOR, pack_id=pack["id"], key="x", label="X", value=1)


def test_returned_pack_resubmits_and_report(clinic, tmp_path):
    store = clinic["store"]
    grant = _active_grant(clinic)
    pack = _ready_pack(clinic, grant)
    funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="submitted", submitted_ref="CF-Q1"
    )
    with pytest.raises(RuleError, match="feedback"):
        funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="returned")
    returned = funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="returned", feedback="Outcomes table missing"
    )
    assert returned["status"] == "returned"
    funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="in_review")
    resubmitted = funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="submitted", submitted_ref="CF-Q1-v2"
    )
    assert resubmitted["submission_count"] == 2
    rendered = funder_packs.render_pack(store, pack["id"])
    assert "Q1 report" in rendered["markdown"]
    assert "City Foundation" in rendered["markdown"]
    target = tmp_path / "pack.md"
    funder_packs.write_pack(store, pack["id"], target)
    assert_private_file_mode(target)
    report = funder_packs.funder_pack_report(store, as_of="2026-05-01")
    assert report["by_status"]["submitted"] == 1
