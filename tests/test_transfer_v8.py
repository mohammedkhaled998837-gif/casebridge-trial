from casebridge import impact, interpreter_qa, partners, partnerships, transfer, wellbeing
from casebridge.store import Store
from tests.conftest import ACTOR

PEOPLE_TABLES = (
    "impact_outcomes",
    "impact_indicators",
    "impact_measurements",
    "impact_evidence",
    "wellbeing_checkins",
    "caseload_reviews",
    "caseload_actions",
    "interpreter_credentials",
    "interpreter_reviews",
    "interpreter_feedback",
    "partnership_mous",
    "mou_commitments",
    "joint_protocols",
)


def test_v8_round_trip(clinic, tmp_path):
    store = clinic["store"]
    outcome = impact.add_outcome(store, ACTOR, title="Access", level="short")
    indicator = impact.add_indicator(
        store, ACTOR, outcome_id=outcome["id"], name="Reached", target_value=100
    )
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start="2026-01-01",
        period_end="2026-03-31",
        value=80,
    )
    wellbeing.record_checkin(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        energy=3,
        workload=3,
        support=4,
        checked_on="2026-02-01",
    )
    interpreter_qa.add_credential(
        store, ACTOR, interpreter_id=clinic["interpreter"]["id"], verified_on="2026-01-01"
    )
    partner = partners.add_partner(
        store, ACTOR, organisation="Alliance", issue_areas="housing", response_target_days=7
    )
    mou = partnerships.create_mou(
        store, ACTOR, partner_id=partner["id"], title="MOU", starts_on="2026-02-01"
    )
    partnerships.add_protocol(store, ACTOR, mou_id=mou["id"], title="Referrals")
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 51
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["impact_measurements"] == 1
        assert counts["wellbeing_checkins"] == 1
        assert counts["joint_protocols"] == 1
    finally:
        fresh.close()


def test_v7_bundle_imports_with_empty_caseload_credentials_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 7
    for table in PEOPLE_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in PEOPLE_TABLES)
    finally:
        fresh.close()
