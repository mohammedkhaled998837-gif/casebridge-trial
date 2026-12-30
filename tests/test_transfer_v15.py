"""Schema v15 export/import round trip and pre-v15 bundle import."""

from casebridge import disbursements, donations, it_access, timesheets, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, CHOICES, make_matter

ROUND14_TABLES = (
    "fundraising_appeals",
    "donors",
    "donation_pledges",
    "donations",
    "timesheets",
    "time_entries",
    "matter_disbursements",
    "client_expense_claims",
    "it_systems",
    "system_access_grants",
    "access_reviews",
    "access_review_items",
)


def _seed(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    appeal = donations.add_appeal(
        store,
        ACTOR,
        code="WINTER26",
        title="Winter appeal",
        starts_on="2026-01-01",
        ends_on="2026-03-31",
        target_cents=100_000,
    )
    donations.transition_appeal(store, ACTOR, appeal["id"], to_status="active", on="2026-01-01")
    donor = donations.add_donor(store, ACTOR, name="Pat Donor")
    pledge = donations.add_pledge(
        store,
        ACTOR,
        donor_id=donor["id"],
        amount_cents=1_000,
        starts_on="2026-01-15",
        appeal_id=appeal["id"],
    )
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-01-15", pledge_id=pledge["id"]
    )
    sheet = timesheets.create_timesheet(
        store,
        ACTOR,
        max_week_minutes=4800,
        staff_id=clinic["attorney"]["id"],
        week_start_on="2026-01-05",
        contracted_minutes=2_250,
    )
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=480,
        matter_id=matter["id"],
    )
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court fee",
        amount_cents=12_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-01-10",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Bus fare",
        amount_cents=600,
        expense_on="2026-01-20",
        choices=CHOICES,
    )
    system = it_access.add_system(
        store,
        ACTOR,
        name="Case Manager Pro",
        category="case_management",
        owner_staff_id=clinic["supervisor"]["id"],
        criticality="critical",
        licence_seats=5,
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
    )
    it_access.create_review(
        store,
        ACTOR,
        system_id=system["id"],
        reviewer_staff_id=clinic["attorney"]["id"],
        due_on="2026-02-01",
    )


def test_v15_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND14_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND14_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            donations.donations_report(target, as_of="2026-02-01", thank_target_days=None)[
                "totals"
            ]["received_cents"]
            == 1_000
        )
        assert (
            it_access.it_access_report(target, as_of="2026-01-22", renewal_window_days=None)[
                "totals"
            ]["active_grants"]
            == 1
        )
    finally:
        target.close()


def test_v14_bundle_imports_with_donations_timesheets_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 14
    for table in ROUND14_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND14_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
