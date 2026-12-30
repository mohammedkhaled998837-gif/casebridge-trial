"""Schema v14 export/import round trip and pre-v14 bundle import."""

from casebridge import assets, cpd, data_protection, insurance, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND13_TABLES = (
    "cpd_requirements",
    "cpd_activities",
    "cpd_goals",
    "assets",
    "asset_events",
    "asset_audits",
    "asset_audit_items",
    "data_requests",
    "data_breaches",
    "breach_actions",
    "insurance_policies",
    "insurance_claims",
)


def _seed(clinic):
    store = clinic["store"]
    req = cpd.add_requirement(
        store,
        ACTOR,
        role="attorney",
        title="2026 CPD",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        required_minutes=300,
    )
    activity = cpd.log_activity(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Seminar",
        occurred_on="2026-03-10",
        minutes=300,
        evidence_ref="cert-1",
        requirement_id=req["id"],
    )
    cpd.decide_activity(
        store,
        ACTOR,
        activity["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-03-12",
    )
    cpd.add_goal(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Shadow a hearing",
        due_on="2026-06-01",
        supervisor_staff_id=clinic["supervisor"]["id"],
    )
    asset = assets.add_asset(
        store, ACTOR, tag="LT-001", name="Laptop", category="laptop", purchase_cents=120_000
    )
    assets.assign_asset(
        store, ACTOR, asset["id"], staff_id=clinic["attorney"]["id"], on="2026-01-10"
    )
    audit = assets.create_audit(
        store,
        ACTOR,
        title="Stocktake",
        lead_staff_id=clinic["supervisor"]["id"],
        started_on="2026-03-01",
        due_on="2026-03-15",
    )
    assets.check_audit_item(store, ACTOR, audit["items"][0]["id"], result="seen", on="2026-03-10")
    data_protection.add_request(
        store, ACTOR, kind="access", requester_name="Sam Lee", received_on="2026-01-05"
    )
    breach = data_protection.add_breach(
        store,
        ACTOR,
        summary="Misdirected email",
        discovered_on="2026-02-01",
        severity="high",
        affected_count=1,
    )
    data_protection.add_breach_action(
        store, ACTOR, breach_id=breach["id"], title="Retrain", due_on="2026-02-15"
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
    insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-1",
        title="Allegation",
        incident_on="2026-03-01",
        reported_on="2026-03-05",
        amount_claimed_cents=40_000,
    )


def test_v14_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 46
    for table in ROUND13_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND13_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = insurance.insurance_report(target, as_of="2026-06-01")
        assert report["totals"]["open_claims"] == 1
        assert cpd.cpd_report(target, as_of="2026-06-01")["totals"]["staff_met"] == 1
    finally:
        target.close()


def test_v13_bundle_imports_with_cpd_assets_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 13
    for table in ROUND13_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND13_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
