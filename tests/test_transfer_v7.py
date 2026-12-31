from casebridge import digital, premises, risks, strategy, transfer
from casebridge.store import Store
from tests.conftest import ACTOR


def test_v7_round_trip(clinic, tmp_path):
    store = clinic["store"]
    plan = strategy.create_plan(
        store, ACTOR, title="Plan", period_start="2027-01-01", period_end="2029-12-31"
    )
    strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="Access")
    risks.add_risk(store, ACTOR, title="Lease", likelihood=3, impact=4)
    site = premises.add_premises(store, ACTOR, name="Hub")
    session = digital.schedule_session(
        store,
        ACTOR,
        title="Email",
        starts_at="2027-01-10T10:00+00:00",
        ends_at="2027-01-10T12:00+00:00",
        premises_id=site["id"],
    )
    digital.book_attendee(store, ACTOR, session_id=session["id"], display_name="Walk-in")
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 51
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["strategic_plans"] == 1
        assert counts["risks"] == 1
        assert counts["digital_attendees"] == 1
    finally:
        fresh.close()


def test_v6_bundle_imports_with_empty_digital_strategy_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 6
    for table in (
        "strategic_plans",
        "strategic_objectives",
        "kpis",
        "kpi_measurements",
        "risks",
        "risk_actions",
        "premises",
        "premises_checks",
        "maintenance_jobs",
        "digital_sessions",
        "digital_attendees",
    ):
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["premises"] == 0
    finally:
        fresh.close()
