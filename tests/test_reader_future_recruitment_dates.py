"""Future-dated recruitment steps must be refused by field name.

Hand calculation: the volunteer applied 29 days ago to a campaign
whose window runs from 29 days ago to 90 days ahead. Naming a day
17 days ahead for the application, a stage move, completing or
no-showing an interview, requesting/receiving/verifying a check,
expiring checks, or completing an event must record nothing: no
application, no stage move, the interview stays scheduled, no
check exists and none is current, and the event stays planned.
The same steps today record once: interview scores 5, 4, 4 average
4.33, both required checks verify current with expiry a year
ahead, expiring as of today expires 0, and an event with 8
registrations and 6 attendees has attendance 75.0%. Campaign
windows, a scheduled interview, check due/expiry dates, a planned
event and cancelling a future interview stay legitimate plans.
"""

from datetime import date, timedelta

import pytest

from casebridge import recruitment, recruitment_checks, volunteers
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_recruitment_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    past = (today - timedelta(days=29)).isoformat()
    future = (today + timedelta(days=17)).isoformat()
    volunteer = volunteers.add_volunteer(store, ACTOR, full_name="Vera Volunteer", applied_on=past)
    campaign = recruitment.create_campaign(
        store,
        ACTOR,
        title="Winter intake",
        role_title="Intake support",
        issue_area="housing",
        target_recruits=2,
        starts_on=past,
        ends_on=(today + timedelta(days=90)).isoformat(),
    )
    recruitment.transition_campaign(store, ACTOR, campaign["id"], to_status="open")

    with pytest.raises(ValidationError, match="applied_on cannot be in the future"):
        recruitment.add_application(
            store,
            ACTOR,
            campaign_id=campaign["id"],
            volunteer_id=volunteer["id"],
            applied_on=future,
        )
    assert recruitment.list_applications(store) == []

    application = recruitment.add_application(
        store, ACTOR, campaign_id=campaign["id"], volunteer_id=volunteer["id"], applied_on=past
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        recruitment.transition_application(
            store, ACTOR, application["id"], to_stage="screening", on=future
        )
    assert recruitment.list_applications(store)[0]["stage"] == "applied"
    recruitment.transition_application(
        store, ACTOR, application["id"], to_stage="screening", on=today.isoformat()
    )

    interview = recruitment.schedule_interview(
        store,
        ACTOR,
        application_id=application["id"],
        scheduled_on=future,
        interviewer_staff_id=clinic["supervisor"]["id"],
    )
    with pytest.raises(ValidationError, match="scheduled_on cannot be in the future"):
        recruitment.complete_interview(
            store,
            ACTOR,
            interview["id"],
            outcome="recommend",
            motivation=5,
            availability=4,
            communication=4,
        )
    with pytest.raises(ValidationError, match="scheduled_on cannot be in the future"):
        recruitment.transition_interview(store, ACTOR, interview["id"], to_status="no_show")
    assert recruitment.list_interviews(store)[0]["status"] == "scheduled"
    cancelled = recruitment.transition_interview(
        store, ACTOR, interview["id"], to_status="cancelled"
    )
    assert cancelled["status"] == "cancelled"

    today_interview = recruitment.schedule_interview(
        store,
        ACTOR,
        application_id=application["id"],
        scheduled_on=today.isoformat(),
        interviewer_staff_id=clinic["supervisor"]["id"],
    )
    done = recruitment.complete_interview(
        store,
        ACTOR,
        today_interview["id"],
        outcome="recommend",
        motivation=5,
        availability=4,
        communication=4,
    )
    assert done["average_score"] == 4.33

    for kind in ("reference", "identity"):
        with pytest.raises(ValidationError, match="requested_on cannot be in the future"):
            recruitment_checks.request_check(
                store, ACTOR, volunteer_id=volunteer["id"], kind=kind, requested_on=future
            )
    assert recruitment_checks.list_checks(store) == []

    for kind in ("reference", "identity"):
        check = recruitment_checks.request_check(
            store,
            ACTOR,
            volunteer_id=volunteer["id"],
            kind=kind,
            requested_on=past,
            due_on=(today + timedelta(days=30)).isoformat(),
        )
        with pytest.raises(ValidationError, match="on cannot be in the future"):
            recruitment_checks.transition_check(
                store, ACTOR, check["id"], to_status="received", on=future
            )
        recruitment_checks.transition_check(
            store, ACTOR, check["id"], to_status="received", on=today.isoformat()
        )
        with pytest.raises(ValidationError, match="on cannot be in the future"):
            recruitment_checks.transition_check(
                store,
                ACTOR,
                check["id"],
                to_status="verified",
                on=future,
                verified_by_staff_id=clinic["supervisor"]["id"],
            )
        verified = recruitment_checks.transition_check(
            store,
            ACTOR,
            check["id"],
            to_status="verified",
            on=today.isoformat(),
            verified_by_staff_id=clinic["supervisor"]["id"],
            expires_on=(today + timedelta(days=365)).isoformat(),
        )
        assert verified["status"] == "verified"

    checks = recruitment_checks.list_checks(store)
    assert sorted((check["kind"], check["current"]) for check in checks) == [
        ("identity", True),
        ("reference", True),
    ]
    with pytest.raises(ValidationError, match="as_of cannot be in the future"):
        recruitment_checks.expire_checks(
            store, ACTOR, as_of=(today + timedelta(days=400)).isoformat()
        )
    assert recruitment_checks.expire_checks(store, ACTOR, as_of=today.isoformat()) == {
        "expired": 0,
        "as_of": today.isoformat(),
    }

    event = recruitment_checks.create_event(
        store, ACTOR, title="Open evening", held_on=future, capacity=10
    )
    with pytest.raises(ValidationError, match="held_on cannot be in the future"):
        recruitment_checks.complete_event(store, ACTOR, event["id"], registrations=8, attendees=6)
    assert recruitment_checks.list_events(store)[0]["status"] == "planned"
    recruitment_checks.cancel_event(store, ACTOR, event["id"])

    today_event = recruitment_checks.create_event(
        store, ACTOR, title="Open morning", held_on=today.isoformat(), capacity=10
    )
    held = recruitment_checks.complete_event(
        store, ACTOR, today_event["id"], registrations=8, attendees=6
    )
    assert held["status"] == "held"
    assert held["attendance_rate_pct"] == 75.0
