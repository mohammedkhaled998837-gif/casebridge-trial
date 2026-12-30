"""CPD progress as of a past day keeps that day's totals.

Hand calculation: requirement 600 minutes. A 300-minute activity on
2026-03-10 verified 2026-04-10, and a 300-minute activity on
2026-04-05 verified 2026-04-12. As of 2026-03-31 neither decision
had happened and the April activity had not occurred, so verified
is 0 and pending is 300 (not met). As of 2026-04-10 the first is
verified and the second still pending: 300/300. As of 2026-04-30
both are verified: 600/0, met. A goal due 2026-04-01 resolved
2026-04-20 is still open and overdue as of 2026-04-15.
"""

from casebridge import cpd
from tests.conftest import ACTOR


def test_cpd_progress_and_report_as_of_past_day(clinic):
    store = clinic["store"]
    req = cpd.add_requirement(
        store,
        ACTOR,
        role="attorney",
        title="2026 attorney CPD",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        required_minutes=600,
    )
    march = cpd.log_activity(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="March seminar",
        occurred_on="2026-03-10",
        minutes=300,
        evidence_ref="cert-1",
        requirement_id=req["id"],
    )
    cpd.decide_activity(
        store,
        ACTOR,
        march["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-04-10",
    )
    april = cpd.log_activity(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="April seminar",
        occurred_on="2026-04-05",
        minutes=300,
        evidence_ref="cert-2",
        requirement_id=req["id"],
    )
    cpd.decide_activity(
        store,
        ACTOR,
        april["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-04-12",
    )
    goal = cpd.add_goal(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Shadow a hearing",
        due_on="2026-04-01",
        supervisor_staff_id=clinic["supervisor"]["id"],
    )
    cpd.resolve_goal(
        store, ACTOR, goal["id"], status="achieved", evidence="Notes filed", on="2026-04-20"
    )

    def progress(day):
        detail = cpd.list_requirements(store, role="attorney", as_of=day)[0]
        return detail["staff_progress"][0]

    march_end = progress("2026-03-31")
    assert march_end["verified_minutes"] == 0
    assert march_end["pending_minutes"] == 300
    assert march_end["remaining_minutes"] == 600 and not march_end["met"]

    april_tenth = progress("2026-04-10")
    assert april_tenth["verified_minutes"] == 300
    assert april_tenth["pending_minutes"] == 300
    assert not april_tenth["met"]

    april_end = progress("2026-04-30")
    assert april_end["verified_minutes"] == 600
    assert april_end["pending_minutes"] == 0 and april_end["met"]

    report = cpd.cpd_report(store, as_of="2026-03-31")
    assert report["totals"]["staff_met"] == 0
    assert report["totals"]["pending_verification"] == 1
    assert report["verified_by_category"] == []

    report = cpd.cpd_report(store, as_of="2026-04-15")
    assert report["totals"]["staff_met"] == 1
    assert report["totals"]["pending_verification"] == 0
    assert report["verified_by_category"][0]["minutes"] == 600
    assert report["totals"]["overdue_goals"] == 1
    assert report["overdue_goals"][0]["status"] == "open"
