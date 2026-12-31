from casebridge import annual_report, involvement, recruitment, transfer, volunteers
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND8_TABLES = (
    "involvement_panels",
    "panel_members",
    "panel_meetings",
    "panel_attendance",
    "panel_recommendations",
    "panel_expenses",
    "recruitment_campaigns",
    "recruitment_applications",
    "volunteer_interviews",
    "volunteer_checks",
    "recruitment_events",
    "schedule_reviews",
    "schedule_policy_reviews",
    "destruction_batches",
    "destruction_batch_items",
    "destruction_log",
    "annual_reports",
    "annual_report_sections",
    "annual_report_figures",
)


def test_v9_round_trip(clinic, tmp_path):
    store = clinic["store"]
    panel = involvement.create_panel(store, ACTOR, name="Voices", focus="housing")
    involvement.add_member(
        store, ACTOR, panel_id=panel["id"], display_name="Jo", consent_to_contact=True
    )
    campaign = recruitment.create_campaign(store, ACTOR, title="Spring", target_recruits=2)
    recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="open")
    volunteer = volunteers.add_volunteer(store, ACTOR, full_name="Vera", applied_on="2026-01-01")
    recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
    )
    annual_report.create_report(store, ACTOR, year=2026, summary="Year summary.")
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 51
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["involvement_panels"] == 1
        assert counts["panel_members"] == 1
        assert counts["recruitment_applications"] == 1
        assert counts["annual_reports"] == 1
    finally:
        fresh.close()


def test_v8_bundle_imports_with_empty_involvement_annual_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 8
    for table in ROUND8_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in ROUND8_TABLES)
    finally:
        fresh.close()
