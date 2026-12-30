"""Language access planning: plans, provisions, materials, requests."""

import pytest

from casebridge import language_access, language_materials
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, make_person


def _plan(clinic):
    return language_access.create_plan(
        clinic["store"],
        ACTOR,
        title="2026 language access",
        period_start="2026-01-01",
        period_end="2026-12-31",
        owner_staff_id=clinic["supervisor"]["id"],
        target_coverage_bp=8000,
    )


def test_plan_activation_requires_provision_and_no_overlap(clinic):
    store = clinic["store"]
    plan = _plan(clinic)
    with pytest.raises(RuleError, match="requires a provision"):
        language_access.transition_plan(store, ACTOR, plan["id"], to_status="active")
    language_access.add_provision(
        store,
        ACTOR,
        plan_id=plan["id"],
        language="ar",
        provider="City Interpreters",
        status="in_place",
        capacity_sessions=40,
        cost_cents=50000,
    )
    active = language_access.transition_plan(store, ACTOR, plan["id"], to_status="active")
    assert active["status"] == "active"
    second = _plan(clinic)
    language_access.add_provision(
        store,
        ACTOR,
        plan_id=second["id"],
        language="es",
        provider="City Interpreters",
        status="in_place",
    )
    with pytest.raises(RuleError, match="already active"):
        language_access.transition_plan(store, ACTOR, second["id"], to_status="active")
    with pytest.raises(RuleError, match="review note"):
        language_access.transition_plan(store, ACTOR, plan["id"], to_status="closed")
    closed = language_access.transition_plan(
        store, ACTOR, plan["id"], to_status="closed", review_note="year reviewed"
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        language_access.add_provision(store, ACTOR, plan_id=plan["id"], language="fr")


def test_provision_rules(clinic):
    store = clinic["store"]
    plan = _plan(clinic)
    with pytest.raises(RuleError, match="name its provider"):
        language_access.add_provision(
            store, ACTOR, plan_id=plan["id"], language="ar", status="in_place"
        )
    provision = language_access.add_provision(
        store, ACTOR, plan_id=plan["id"], language="ar", status="gap"
    )
    with pytest.raises(RuleError, match="already exists"):
        language_access.add_provision(store, ACTOR, plan_id=plan["id"], language="ar")
    with pytest.raises(RuleError, match="name its provider"):
        language_access.transition_provision(store, ACTOR, provision["id"], to_status="in_place")
    in_place = language_access.transition_provision(
        store, ACTOR, provision["id"], to_status="in_place", provider="City Interpreters"
    )
    assert in_place["provider"] == "City Interpreters"
    language_access.transition_provision(store, ACTOR, provision["id"], to_status="retired")
    with pytest.raises(StateError):
        language_access.transition_provision(store, ACTOR, provision["id"], to_status="planned")


def test_materials_review_cycle(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError, match="reviewed_on"):
        language_materials.add_material(
            store, ACTOR, title="Housing rights", language="ar", status="published"
        )
    material = language_materials.add_material(
        store,
        ACTOR,
        title="Housing rights",
        language="ar",
        status="published",
        reviewed_on="2025-01-01",
        review_due_on="2026-01-01",
    )
    listed = language_materials.list_materials(store, as_of="2026-02-01")
    assert listed[0]["review_overdue"] is True
    language_materials.transition_material(store, ACTOR, material["id"], to_status="under_review")
    republished = language_materials.transition_material(
        store,
        ACTOR,
        material["id"],
        to_status="published",
        reviewed_on="2026-02-01",
        review_due_on="2027-02-01",
    )
    assert republished["reviewed_on"] == "2026-02-01"
    with pytest.raises(RuleError, match="already exists"):
        language_materials.add_material(store, ACTOR, title="Housing rights", language="ar")


def test_requests_and_report_gaps(clinic):
    store = clinic["store"]
    # Clinic fixture: attorney en/es, supervisor en, interpreter es/pt.
    make_person(store, name="Ana", language="es")
    make_person(store, name="Omar", language="ar")
    make_person(store, name="Layla", language="ar")
    plan = _plan(clinic)
    language_access.add_provision(store, ACTOR, plan_id=plan["id"], language="ar", status="gap")
    language_access.transition_plan(store, ACTOR, plan["id"], to_status="active")
    request = language_materials.log_request(store, ACTOR, language="ar", requested_on="2026-01-05")
    fulfilled = language_materials.log_request(
        store, ACTOR, language="es", requested_on="2026-01-05"
    )
    language_materials.transition_request(
        store, ACTOR, fulfilled["id"], to_status="fulfilled", on="2026-01-07"
    )
    unmet = language_materials.log_request(store, ACTOR, language="ar", requested_on="2026-01-06")
    language_materials.transition_request(
        store, ACTOR, unmet["id"], to_status="unmet", on="2026-01-09"
    )
    with pytest.raises(StateError):
        language_materials.transition_request(store, ACTOR, unmet["id"], to_status="fulfilled")
    report = language_materials.language_report(store, as_of="2026-01-15")
    assert report["total_persons"] == 3
    assert [g["language"] for g in report["gaps"]] == ["ar"]
    assert report["coverage_bp"] == 3333
    assert report["target_met"] is False
    assert report["requests"] == {
        "open": 1,
        "fulfilled": 1,
        "unmet": 1,
        "fulfilment_rate_bp": 5000,
        "mean_wait_days": 2.0,
    }
    open_requests = language_materials.list_requests(store, status="open", as_of="2026-01-15")
    assert open_requests[0]["id"] == request["id"]
    assert open_requests[0]["wait_days"] == 10
    # Putting Arabic provision in place closes the gap and meets target.
    provision = language_access.list_provisions(store, language="ar")[0]
    language_access.transition_provision(
        store, ACTOR, provision["id"], to_status="in_place", provider="City Interpreters"
    )
    report2 = language_materials.language_report(store, as_of="2026-01-15")
    assert report2["gaps"] == []
    assert report2["coverage_bp"] == 10000
    assert report2["target_met"] is True
