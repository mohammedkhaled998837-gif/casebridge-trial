"""Schema v10 export/import round trip and pre-v10 bundle import."""

from casebridge import equality, funder_packs, funding, language_access, supervision, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, make_person

ROUND9_TABLES = (
    "equality_profiles",
    "equality_benchmarks",
    "equality_actions",
    "language_access_plans",
    "language_provisions",
    "language_materials",
    "language_requests",
    "supervision_arrangements",
    "supervision_sessions",
    "supervision_actions",
    "funder_report_packs",
    "funder_report_requirements",
    "funder_report_figures",
    "funder_report_queries",
)


def test_v10_round_trip(clinic, tmp_path):
    store = clinic["store"]
    person = make_person(store, name="Omar", language="ar")
    equality.set_profile(store, ACTOR, person_id=person["id"], gender="male")
    plan = language_access.create_plan(
        store, ACTOR, title="Plan", period_start="2026-01-01", period_end="2026-12-31"
    )
    language_access.add_provision(store, ACTOR, plan_id=plan["id"], language="ar", status="gap")
    supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=clinic["attorney"]["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        starts_on="2026-01-01",
    )
    programme = funding.add_programme(store, ACTOR, name="Housing", issue_area="housing")
    grant = funding.add_grant(
        store, ACTOR, programme_id=programme["id"], funder="City", amount_cents=1000, currency="EGP"
    )
    funder_packs.create_pack(
        store,
        ACTOR,
        grant_id=grant["id"],
        title="Q1",
        period_start="2026-01-01",
        period_end="2026-03-31",
    )
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 50
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["equality_profiles"] == 1
        assert counts["language_provisions"] == 1
        assert counts["supervision_arrangements"] == 1
        assert counts["funder_report_packs"] == 1
        assert counts["funder_report_requirements"] == 4
    finally:
        fresh.close()


def test_v9_bundle_imports_with_empty_equality_language_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 9
    for table in ROUND9_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in ROUND9_TABLES)
    finally:
        fresh.close()
