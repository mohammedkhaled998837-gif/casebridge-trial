import pytest

from casebridge import (
    annual_report,
    involvement,
    involvement_actions,
    records_log,
    records_schedule,
    recruitment,
    recruitment_checks,
    volunteers,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, CHOICES


def test_panel_close_after_deferral_and_expense_eligibility(clinic):
    store = clinic["store"]
    panel = involvement.create_panel(store, ACTOR, name="Voices", target_members=1)
    member = involvement.add_member(
        store,
        ACTOR,
        panel_id=panel["id"],
        display_name="Jo",
        consent_to_contact=True,
        expenses_eligible=False,
    )
    involvement.transition_member(store, ACTOR, member["id"], to_status="active")
    involvement.transition_panel(store, ACTOR, panel["id"], to_status="active")
    with pytest.raises(RuleError, match="not eligible"):
        involvement_actions.claim_expense(
            store, ACTOR, member_id=member["id"], amount_cents=500, choices=CHOICES
        )
    rec = involvement_actions.add_recommendation(
        store, ACTOR, panel_id=panel["id"], title="Later", proposed_on="2026-01-05"
    )
    involvement_actions.transition_recommendation(
        store, ACTOR, rec["id"], to_status="deferred", on="2026-01-06"
    )
    closed = involvement.transition_panel(
        store, ACTOR, panel["id"], to_status="closed", on="2026-02-01"
    )
    assert closed["ends_on"] == "2026-02-01"
    with pytest.raises(StateError, match="closed"):
        involvement.add_member(store, ACTOR, panel_id=panel["id"], display_name="Kim")


def test_application_stage_date_regression_and_duplicate_check(clinic):
    store = clinic["store"]
    campaign = recruitment.create_campaign(store, ACTOR, title="Spring")
    recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="open")
    volunteer = volunteers.add_volunteer(store, ACTOR, full_name="Vera", applied_on="2026-01-01")
    app = recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
    )
    recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="screening", on="2026-01-10"
    )
    with pytest.raises(RuleError, match="predate"):
        recruitment.transition_application(
            store, ACTOR, app["id"], to_stage="interview", on="2026-01-09"
        )
    recruitment_checks.request_check(
        store, ACTOR, volunteer_id=volunteer["id"], kind="reference", requested_on="2026-01-10"
    )
    with pytest.raises(RuleError, match="already has an open"):
        recruitment_checks.request_check(
            store, ACTOR, volunteer_id=volunteer["id"], kind="reference", requested_on="2026-01-11"
        )


def test_annual_period_and_figure_key_validation(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError, match="exceed a year"):
        annual_report.create_report(
            store, ACTOR, year=2026, period_start="2026-01-01", period_end="2027-06-01"
        )
    report = annual_report.create_report(store, ACTOR, year=2026)
    with pytest.raises(ValidationError, match="snake_case"):
        annual_report.add_figure(
            store, ACTOR, report_id=report["id"], key="Bad Key", label="Bad", value=1
        )


def test_batch_approve_empty_and_certificate_before_completion(clinic):
    store = clinic["store"]
    batch = records_schedule.create_batch(
        store, ACTOR, title="Empty", scheduled_on="2026-03-01", method="shredding"
    )
    with pytest.raises(RuleError, match="at least one pending item"):
        records_schedule.approve_batch(
            store, ACTOR, batch["id"], approved_by_staff_id=clinic["supervisor"]["id"]
        )
    with pytest.raises(StateError, match="no certificate"):
        records_log.verify_certificate(store, batch["id"])
    cancelled = records_schedule.cancel_batch(store, ACTOR, batch["id"])
    assert cancelled["status"] == "cancelled"
