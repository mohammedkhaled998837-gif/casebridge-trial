"""donations timesheets edges: attention, CSV guards, health, metrics, refusals."""

import pytest

from casebridge import attention, disbursements, donations, it_access, observability, timesheets
from casebridge.csv_exports import EXPORT_QUERIES
from casebridge.csv_import import export_csv_text
from casebridge.errors import NotFoundError, ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter


def _seed(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    appeal = donations.add_appeal(
        store,
        ACTOR,
        code="OLD26",
        title="Old appeal",
        starts_on="2025-01-01",
        ends_on="2025-03-31",
        target_cents=50_000,
    )
    donations.transition_appeal(store, ACTOR, appeal["id"], to_status="active", on="2025-01-01")
    donor = donations.add_donor(
        store, ACTOR, name="Secret Donor", contact="secret@example.org", consent_to_contact=True
    )
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=2_000,
        received_on="2026-01-05",
        donor_id=donor["id"],
        appeal_id=appeal["id"],
    )
    donations.add_pledge(
        store, ACTOR, donor_id=donor["id"], amount_cents=500, starts_on="2026-01-01"
    )
    sheet = timesheets.create_timesheet(
        store,
        ACTOR,
        max_week_minutes=4800,
        staff_id=clinic["attorney"]["id"],
        week_start_on="2026-01-26",
    )
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-26",
        minutes=480,
    )
    timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-02-02")
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Sensitive expert description",
        amount_cents=12_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        payee="Sensitive Payee",
        incurred_on="2026-01-10",
        recovery_due_on="2026-02-01",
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
    disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-15")
    disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        description="Sensitive travel detail",
        amount_cents=600,
        expense_on="2026-01-05",
        choices=CHOICES,
        receipt_ref="SECRET-RECEIPT",
    )
    system = it_access.add_system(
        store,
        ACTOR,
        name="Case Manager Pro",
        owner_staff_id=clinic["supervisor"]["id"],
        criticality="critical",
        licence_seats=5,
        licence_renewal_on="2026-02-20",
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
        expires_on="2026-02-01",
    )
    return system


def test_attention_surfaces_donations_timesheets_items(clinic):
    _seed(clinic)
    # 2026-02-04 is a Wednesday; last completed week starts 2026-01-26.
    report = attention.attention_report(clinic["store"], as_of="2026-02-04", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("donations", "medium") in areas  # overdue pledge / open appeal
    assert ("donations", "low") in areas  # unthanked
    assert ("timesheets", "medium") in areas  # awaiting decision
    assert ("disbursements", "high") in areas  # recovery overdue
    assert ("it_access", "medium") in areas  # renewal due / review overdue / expiry
    messages = " ".join(item["message"] for item in report["items"])
    assert "Secret Donor" not in messages
    assert "Sensitive" not in messages


def test_csv_exports_are_metadata_only(clinic):
    _seed(clinic)
    store = clinic["store"]
    for entity in (
        "fundraising_appeals",
        "donors",
        "donations",
        "donation_pledges",
        "timesheets",
        "time_entries",
        "matter_disbursements",
        "client_expense_claims",
        "it_systems",
        "system_access_grants",
        "access_reviews",
    ):
        assert entity in EXPORT_QUERIES
    assert "name" not in EXPORT_QUERIES["donors"][0]
    assert "contact" not in EXPORT_QUERIES["donors"][0]
    assert "description" not in EXPORT_QUERIES["matter_disbursements"][0]
    assert "payee" not in EXPORT_QUERIES["matter_disbursements"][0]
    assert "description" not in EXPORT_QUERIES["client_expense_claims"][0]
    assert "receipt_ref" not in EXPORT_QUERIES["client_expense_claims"][0]
    assert "note" not in EXPORT_QUERIES["time_entries"][0]
    donors_csv = export_csv_text(store, "donors")
    assert "Secret Donor" not in donors_csv and "secret@example.org" not in donors_csv
    disb_csv = export_csv_text(store, "matter_disbursements")
    assert "Sensitive" not in disb_csv and "12000" in disb_csv
    claims_csv = export_csv_text(store, "client_expense_claims")
    assert "SECRET-RECEIPT" not in claims_csv and "Sensitive" not in claims_csv


def test_health_and_metrics_counts(clinic):
    _seed(clinic)
    store = clinic["store"]
    health = observability.health(store)
    assert health["schema_version"] == 46
    assert health["counts"]["donations"] == 1
    assert health["counts"]["it_systems"] == 1
    assert health["active_appeals"] == 1
    assert health["timesheets_awaiting_decision"] == 1
    assert health["active_access_grants"] == 1
    metrics = observability.metrics_text(store)
    for gauge in (
        "casebridge_active_appeals 1",
        "casebridge_timesheets_awaiting_decision 1",
        "casebridge_active_access_grants 1",
        "casebridge_active_it_systems 1",
    ):
        assert gauge in metrics


def test_guard_edges(clinic):
    store = clinic["store"]
    with pytest.raises(NotFoundError):
        donations.transition_appeal(store, ACTOR, 999, to_status="active")
    with pytest.raises(ValidationError):
        timesheets.create_timesheet(
            store,
            ACTOR,
            max_week_minutes=4800,
            staff_id=clinic["attorney"]["id"],
            week_start_on="2026-01-06",
        )
    with pytest.raises(NotFoundError):
        disbursements.pay_disbursement(store, ACTOR, 999)
    with pytest.raises(ValidationError):
        it_access.add_system(store, ACTOR, name="Vault", criticality="critical")
    with pytest.raises(ValidationError):
        donations.record_donation(store, ACTOR, amount_cents=0)
