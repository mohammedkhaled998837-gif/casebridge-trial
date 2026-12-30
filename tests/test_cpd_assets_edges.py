"""cpd assets edges: attention, CSV guards, health, metrics, refusals."""

import pytest
from conftest import CHOICES

from casebridge import assets, attention, cpd, data_protection, insurance, observability
from casebridge.csv_exports import EXPORT_QUERIES
from casebridge.csv_import import export_csv_text
from casebridge.errors import NotFoundError, ValidationError
from tests.conftest import ACTOR


def _seed(clinic):
    store = clinic["store"]
    req = cpd.add_requirement(
        store,
        ACTOR,
        role="attorney",
        title="2025 CPD",
        starts_on="2025-01-01",
        ends_on="2025-12-31",
        required_minutes=600,
    )
    cpd.log_activity(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Seminar",
        occurred_on="2025-06-01",
        minutes=60,
        requirement_id=req["id"],
    )
    asset = assets.add_asset(
        store,
        ACTOR,
        tag="LT-001",
        name="Laptop",
        category="laptop",
        serial="SECRET-SERIAL",
        service_due_on="2026-01-01",
        custodian_staff_id=clinic["attorney"]["id"],
    )
    assets.transition_asset(
        store, ACTOR, asset["id"], to_status="lost", on="2026-02-01", note="Missing from office"
    )
    data_protection.add_request(
        store, ACTOR, kind="access", requester_name="Sam Lee", received_on="2026-01-05"
    )
    data_protection.add_breach(
        store,
        ACTOR,
        summary="Sensitive summary text",
        discovered_on="2026-02-01",
        severity="critical",
        affected_count=3,
    )
    policy = insurance.add_policy(
        store,
        ACTOR,
        insurer="Harbor Mutual",
        policy_ref="PI-2026",
        cover_type="professional_indemnity",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        premium_cents=240_000,
    )
    insurance.transition_policy(store, ACTOR, policy["id"], to_status="active", on="2026-01-01")
    return req


def test_attention_surfaces_cpd_assets_items(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-02-10", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("cpd", "high") in areas
    assert ("assets", "high") in areas
    assert ("data_protection", "high") in areas
    assert ("insurance", "high") in areas  # coverage gaps once register in use
    messages = " ".join(item["message"] for item in report["items"])
    assert "Sensitive summary" not in messages
    assert "Sam Lee" not in messages


def test_csv_exports_are_metadata_only(clinic):
    _seed(clinic)
    store = clinic["store"]
    for entity in (
        "cpd_requirements",
        "cpd_activities",
        "assets",
        "data_requests",
        "data_breaches",
        "insurance_policies",
    ):
        assert entity in EXPORT_QUERIES
    assert "requester_name" not in EXPORT_QUERIES["data_requests"][0]
    assert "summary" not in EXPORT_QUERIES["data_breaches"][0]
    assert "root_cause" not in EXPORT_QUERIES["data_breaches"][0]
    assert "serial" not in EXPORT_QUERIES["assets"][0]
    requests_csv = export_csv_text(store, "data_requests")
    assert "Sam Lee" not in requests_csv and "DP-0001" in requests_csv
    breaches_csv = export_csv_text(store, "data_breaches")
    assert "Sensitive summary" not in breaches_csv and "BR-0001" in breaches_csv
    assets_csv = export_csv_text(store, "assets")
    assert "SECRET-SERIAL" not in assets_csv and "LT-001" in assets_csv


def test_health_and_metrics_counts(clinic):
    _seed(clinic)
    store = clinic["store"]
    health = observability.health(store)
    assert health["schema_version"] == 44
    assert health["counts"]["assets"] == 1
    assert health["counts"]["data_breaches"] == 1
    assert health["lost_assets"] == 1
    assert health["cpd_activities_pending_verification"] == 1
    assert health["open_data_requests"] == 1
    assert health["active_insurance_policies"] in (0, 1)  # depends on run date
    metrics = observability.metrics_text(store)
    for gauge in (
        "casebridge_lost_assets 1",
        "casebridge_open_data_requests 1",
        "casebridge_open_data_breaches 1",
        "casebridge_cpd_activities_pending_verification 1",
    ):
        assert gauge in metrics


def test_guard_edges(clinic):
    store = clinic["store"]
    with pytest.raises(NotFoundError):
        assets.assign_asset(store, ACTOR, 999, staff_id=clinic["attorney"]["id"])
    with pytest.raises(ValidationError):
        cpd.add_requirement(
            store,
            ACTOR,
            role="judge",
            title="Bad role",
            starts_on="2026-01-01",
            ends_on="2026-12-31",
            required_minutes=60,
        )
    with pytest.raises(ValidationError):
        data_protection.add_request(store, ACTOR, kind="access", requester_name="  ")
    with pytest.raises(ValidationError):
        insurance.add_policy(
            store,
            ACTOR,
            insurer="Harbor",
            policy_ref="X-1",
            cover_type="life",
            starts_on="2026-01-01",
            ends_on="2026-12-31",
        )
    with pytest.raises(ValidationError):  # blank actor
        assets.add_asset(store, " ", tag="LT-9", name="Laptop")
