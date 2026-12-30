import pytest

from casebridge import recruitment, recruitment_checks, volunteers
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def _volunteer(store, name="Vera Volunteer"):
    return volunteers.add_volunteer(store, ACTOR, full_name=name, applied_on="2026-01-01")


def _open_campaign(store, target=2):
    campaign = recruitment.create_campaign(
        store,
        ACTOR,
        title="Spring intake",
        role_title="Intake support",
        issue_area="housing",
        target_recruits=target,
        starts_on="2026-01-01",
        ends_on="2026-03-31",
    )
    return recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="open")


def _verify_check(store, volunteer_id, kind, verifier_id, expires=None):
    check = recruitment_checks.request_check(
        store, ACTOR, volunteer_id=volunteer_id, kind=kind, requested_on="2026-01-10"
    )
    recruitment_checks.transition_check(
        store, ACTOR, check["id"], to_status="received", on="2026-01-15"
    )
    return recruitment_checks.transition_check(
        store,
        ACTOR,
        check["id"],
        to_status="verified",
        on="2026-01-16",
        verified_by_staff_id=verifier_id,
        expires_on=expires,
    )


def test_campaign_application_window_and_close_gate(clinic):
    store = clinic["store"]
    campaign = _open_campaign(store)
    volunteer = _volunteer(store)
    with pytest.raises(RuleError, match="after campaign end"):
        recruitment.add_application(
            store,
            ACTOR,
            campaign_id=campaign["id"],
            volunteer_id=volunteer["id"],
            applied_on="2026-04-01",
        )
    app = recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
        source="university",
    )
    with pytest.raises(RuleError, match="already applied"):
        recruitment.add_application(
            store,
            ACTOR,
            campaign_id=campaign["id"],
            volunteer_id=volunteer["id"],
            applied_on="2026-01-06",
        )
    with pytest.raises(RuleError, match="undecided"):
        recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="closed")
    recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="withdrawn", on="2026-01-20"
    )
    closed = recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="closed")
    assert closed["applications"] == 1


def test_offer_and_acceptance_gates(clinic):
    store = clinic["store"]
    campaign = _open_campaign(store)
    volunteer = _volunteer(store)
    app = recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
    )
    recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="screening", on="2026-01-07"
    )
    interview = recruitment.schedule_interview(
        store,
        ACTOR,
        application_id=app["id"],
        scheduled_on="2026-01-12",
        interviewer_staff_id=clinic["supervisor"]["id"],
    )
    recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="interview", on="2026-01-12"
    )
    with pytest.raises(RuleError, match="completed interview"):
        recruitment.transition_application(
            store, ACTOR, app["id"], to_stage="offered", on="2026-01-13"
        )
    done = recruitment.complete_interview(
        store,
        ACTOR,
        interview["id"],
        outcome="recommend",
        motivation=5,
        availability=4,
        communication=4,
    )
    assert done["average_score"] == 4.33
    recruitment.transition_application(store, ACTOR, app["id"], to_stage="offered", on="2026-01-14")
    with pytest.raises(RuleError, match="verified, current checks"):
        recruitment.transition_application(
            store, ACTOR, app["id"], to_stage="accepted", on="2026-01-20"
        )
    _verify_check(store, volunteer["id"], "reference", clinic["supervisor"]["id"])
    _verify_check(
        store, volunteer["id"], "identity", clinic["supervisor"]["id"], expires="2027-01-15"
    )
    accepted = recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="accepted", on="2026-01-20"
    )
    assert accepted["stage"] == "accepted"
    # Volunteer pipeline moved in step.
    assert volunteers.get_volunteer(store, volunteer["id"])["status"] == "screening"


def test_interview_completion_advances_screening(clinic):
    store = clinic["store"]
    campaign = _open_campaign(store)
    volunteer = _volunteer(store)
    app = recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
    )
    recruitment.transition_application(
        store, ACTOR, app["id"], to_stage="screening", on="2026-01-07"
    )
    interview = recruitment.schedule_interview(
        store, ACTOR, application_id=app["id"], scheduled_on="2026-01-12"
    )
    recruitment.complete_interview(
        store,
        ACTOR,
        interview["id"],
        outcome="reserve",
        motivation=3,
        availability=3,
        communication=3,
    )
    apps = recruitment.list_applications(store, campaign_id=campaign["id"])
    assert apps[0]["stage"] == "interview"


def test_checks_expiry_sweep_and_events(clinic):
    store = clinic["store"]
    volunteer = _volunteer(store)
    check = _verify_check(
        store, volunteer["id"], "reference", clinic["supervisor"]["id"], expires="2026-06-01"
    )
    assert recruitment_checks.expire_checks(store, ACTOR, as_of="2026-05-01")["expired"] == 0
    assert recruitment_checks.expire_checks(store, ACTOR, as_of="2026-06-02")["expired"] == 1
    checks = recruitment_checks.list_checks(store, volunteer_id=volunteer["id"], as_of="2026-06-02")
    assert checks[0]["status"] == "expired" and checks[0]["current"] is False
    assert check["status"] == "verified"
    event = recruitment_checks.create_event(
        store, ACTOR, title="Info evening", held_on="2026-02-01", capacity=20
    )
    with pytest.raises(RuleError, match="capacity"):
        recruitment_checks.complete_event(store, ACTOR, event["id"], registrations=25, attendees=21)
    held = recruitment_checks.complete_event(
        store, ACTOR, event["id"], registrations=16, attendees=12
    )
    assert held["attendance_rate_pct"] == 75.0
    with pytest.raises(StateError):
        recruitment_checks.cancel_event(store, ACTOR, event["id"])


def test_recruitment_report_funnel(clinic):
    store = clinic["store"]
    campaign = _open_campaign(store)
    volunteer = _volunteer(store)
    app = recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-05",
        source="partner",
    )
    report = recruitment_checks.recruitment_report(store, as_of="2026-03-01", stale_target_days=10)
    assert report["stale_target_days"] == 10
    assert report["funnel_by_stage"] == {"applied": 1}
    assert len(report["stale_applications"]) == 1
    assert report["source_effectiveness"]["partner"]["applications"] == 1
    assert app["stage"] == "applied"


def test_stale_application_target_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    campaign = _open_campaign(store)
    volunteer = _volunteer(store)
    recruitment.add_application(
        store,
        ACTOR,
        campaign_id=campaign["id"],
        volunteer_id=volunteer["id"],
        applied_on="2026-01-15",
        source="partner",
    )
    # Hand total: 2026-01-15 to 2026-03-01 is 45 days in stage.
    listed = recruitment.list_applications(store, as_of="2026-03-01")
    assert listed[0]["days_in_stage"] == 45
    assert listed[0]["stale"] is None
    report = recruitment_checks.recruitment_report(store, as_of="2026-03-01", stale_target_days=10)
    assert report["stale_target_days"] == 10
    assert len(report["stale_applications"]) == 1
    for target in (45, 60):
        report = recruitment_checks.recruitment_report(
            store, as_of="2026-03-01", stale_target_days=target
        )
        assert report["stale_applications"] == []
    report = recruitment_checks.recruitment_report(
        store, as_of="2026-03-01", stale_target_days=None
    )
    assert report["stale_target_days"] is None
    assert report["stale_applications"] == []
    with pytest.raises(TypeError, match="stale_target_days"):
        recruitment_checks.recruitment_report(store, as_of="2026-03-01")
    for bad in (-1, True, "soon"):
        with pytest.raises(Exception, match="stale_target_days"):
            recruitment_checks.recruitment_report(store, as_of="2026-03-01", stale_target_days=bad)
    assert not hasattr(recruitment, "STALE_APPLICATION_DAYS")
