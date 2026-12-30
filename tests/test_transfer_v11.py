"""Schema v11 export/import round trip and pre-v11 bundle import."""

from casebridge import accreditation, education, journey, pathways, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND10_TABLES = (
    "education_modules",
    "education_sessions",
    "education_registrations",
    "referral_pathways",
    "referral_pathway_steps",
    "pathway_uses",
    "journey_maps",
    "journey_stages",
    "journey_touchpoints",
    "journey_pain_points",
    "accreditation_frameworks",
    "accreditation_criteria",
    "accreditation_cycles",
    "accreditation_assessments",
    "accreditation_actions",
    "accreditation_visits",
)


def test_v11_round_trip(clinic, tmp_path):
    store = clinic["store"]
    module = education.create_module(
        store,
        ACTOR,
        title="Tenant rights",
        topic="housing",
        learning_outcomes="Know notice periods",
        review_due_on="2027-01-01",
    )
    education.transition_module(store, ACTOR, module["id"], to_status="active")
    pathways.create_pathway(
        store,
        ACTOR,
        name="Housing route",
        issue_area="housing",
        owner_staff_id=clinic["supervisor"]["id"],
    )
    journey.create_map(
        store,
        ACTOR,
        name="Housing journey",
        issue_area="housing",
        owner_staff_id=clinic["supervisor"]["id"],
        seed_default_stages=True,
    )
    framework = accreditation.create_framework(store, ACTOR, name="Standard", version="2026")
    accreditation.seed_default_criteria(store, ACTOR, framework["id"])
    accreditation.transition_framework(store, ACTOR, framework["id"], to_status="active")
    accreditation.create_cycle(
        store,
        ACTOR,
        framework_id=framework["id"],
        title="2026 cycle",
        lead_staff_id=clinic["supervisor"]["id"],
    )
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 46
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["education_modules"] == 1
        assert counts["referral_pathways"] == 1
        assert counts["journey_stages"] == 6
        assert counts["accreditation_criteria"] == 8
        assert counts["accreditation_assessments"] == 8
    finally:
        fresh.close()


def test_v10_bundle_imports_with_empty_education_pathways_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 10
    for table in ROUND10_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in ROUND10_TABLES)
    finally:
        fresh.close()
