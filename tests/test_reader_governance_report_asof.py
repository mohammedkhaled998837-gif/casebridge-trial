"""Past-day governance report stands on that day.

Hand calculation: the March board meets 2026-03-02 and records one
approved decision due 2026-03-20. The April board is scheduled for
2026-04-10. 31 March therefore reads: meetings held 1 and scheduled
1, decisions approved 1, that decision overdue, and the April board
upcoming.

April then holds the April board and implements the decision on
2026-04-12. 30 April reads meetings held 2, decisions implemented
1 and nothing overdue or upcoming. None of April may rewrite
31 March: the decision was still approved and overdue then, and
the April board was still scheduled and upcoming.
"""

from casebridge import governance
from tests.conftest import ACTOR


def test_governance_report_keeps_past_day(clinic):
    store = clinic["store"]
    chair = governance.add_board_member(
        store, ACTOR, full_name="Pat Chair", role="chair", appointed_on="2025-01-01"
    )
    march = governance.schedule_meeting(
        store,
        ACTOR,
        title="March board",
        starts_at="2026-03-02T18:00:00+00:00",
        ends_at="2026-03-02T20:00:00+00:00",
        quorum_required=1,
    )
    governance.record_attendance(store, ACTOR, march["id"], board_member_id=chair["id"])
    governance.transition_meeting(
        store, ACTOR, march["id"], to_status="held", minutes_status="drafted"
    )
    decision = governance.record_decision(
        store,
        ACTOR,
        march["id"],
        title="Open outreach",
        owner_board_member_id=chair["id"],
        due_on="2026-03-20",
    )
    april = governance.schedule_meeting(
        store,
        ACTOR,
        title="April board",
        starts_at="2026-04-10T18:00:00+00:00",
        ends_at="2026-04-10T20:00:00+00:00",
        quorum_required=1,
    )

    march_report = governance.governance_report(store, as_of="2026-03-31")
    assert march_report["meetings_by_status"] == {"held": 1, "scheduled": 1}
    assert march_report["decisions_by_status"] == {"approved": 1}
    assert [row["id"] for row in march_report["overdue_decisions"]] == [decision["id"]]
    assert [row["id"] for row in march_report["upcoming_meetings"]] == [april["id"]]

    governance.record_attendance(store, ACTOR, april["id"], board_member_id=chair["id"])
    governance.transition_meeting(
        store, ACTOR, april["id"], to_status="held", minutes_status="approved"
    )
    governance.implement_decision(store, ACTOR, decision["id"], implemented_on="2026-04-12")

    # updated_at is a wall-clock stamp, not part of how the day stood;
    # implementing the decision in April moves it, so it is the one
    # field left out of the March comparison.
    def without_stamps(report):
        cleaned = dict(report)
        for key in ("overdue_decisions", "upcoming_meetings"):
            cleaned[key] = [
                {field: value for field, value in row.items() if field != "updated_at"}
                for row in report[key]
            ]
        return cleaned

    march_again = governance.governance_report(store, as_of="2026-03-31")
    assert without_stamps(march_again) == without_stamps(march_report)
    april_report = governance.governance_report(store, as_of="2026-04-30")
    assert april_report["meetings_by_status"] == {"held": 2}
    assert april_report["decisions_by_status"] == {"implemented": 1}
    assert april_report["overdue_decisions"] == []
    assert april_report["upcoming_meetings"] == []
