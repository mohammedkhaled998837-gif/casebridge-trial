import pytest

from casebridge import governance
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def seed_board(store):
    chair = governance.add_board_member(
        store,
        ACTOR,
        full_name="Pat Chair",
        role="chair",
        appointed_on="2025-01-01",
        term_ends_on="2027-01-01",
    )
    treasurer = governance.add_board_member(
        store, ACTOR, full_name="Tess Treasurer", role="treasurer", appointed_on="2025-01-01"
    )
    trustee = governance.add_board_member(
        store, ACTOR, full_name="Uma Trustee", appointed_on="2025-06-01", term_ends_on="2026-03-01"
    )
    return chair, treasurer, trustee


def test_officer_roles_unique_and_quorum_capped(clinic):
    store = clinic["store"]
    seed_board(store)
    with pytest.raises(RuleError):
        governance.add_board_member(
            store, ACTOR, full_name="Other Chair", role="chair", appointed_on="2026-01-01"
        )
    with pytest.raises(RuleError):
        governance.schedule_meeting(
            store,
            ACTOR,
            title="Board",
            starts_at="2026-02-01T18:00:00+00:00",
            ends_at="2026-02-01T20:00:00+00:00",
            quorum_required=4,
        )


def test_meeting_quorum_conflicts_and_decisions(clinic):
    store = clinic["store"]
    chair, treasurer, trustee = seed_board(store)
    meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="February board",
        starts_at="2026-02-01T18:00:00+00:00",
        ends_at="2026-02-01T20:00:00+00:00",
        quorum_required=2,
    )
    governance.record_attendance(store, ACTOR, meeting["id"], board_member_id=chair["id"])
    with pytest.raises(RuleError):  # not quorate
        governance.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    with pytest.raises(ValidationError):  # conflict without note
        governance.record_attendance(
            store, ACTOR, meeting["id"], board_member_id=treasurer["id"], conflict_declared=True
        )
    governance.record_attendance(
        store,
        ACTOR,
        meeting["id"],
        board_member_id=treasurer["id"],
        conflict_declared=True,
        conflict_note="Supplier director",
    )
    governance.record_attendance(
        store, ACTOR, meeting["id"], board_member_id=trustee["id"], attendance="apologies"
    )
    held = governance.transition_meeting(
        store, ACTOR, meeting["id"], to_status="held", minutes_status="drafted"
    )
    assert held["quorate"] and held["present_count"] == 2
    with pytest.raises(RuleError):  # approved needs owner
        governance.record_decision(store, ACTOR, meeting["id"], title="Open outreach")
    decision = governance.record_decision(
        store,
        ACTOR,
        meeting["id"],
        title="Open outreach",
        category="operations",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-02-15",
    )
    report = governance.governance_report(store, as_of="2026-02-20")
    assert report["overdue_decisions"][0]["id"] == decision["id"]
    assert report["terms_expiring_90d"][0]["full_name"] == "Uma Trustee"
    assert report["minutes_not_approved"][0]["id"] == meeting["id"]
    done = governance.implement_decision(store, ACTOR, decision["id"], implemented_on="2026-02-21")
    assert done["status"] == "implemented"
    with pytest.raises(StateError):
        governance.implement_decision(store, ACTOR, decision["id"], implemented_on="2026-02-22")


def test_meeting_series_quarterly(clinic):
    store = clinic["store"]
    seed_board(store)
    result = governance.schedule_series(
        store,
        ACTOR,
        title_prefix="Board",
        first_starts_at="2026-01-31T18:00:00+00:00",
        duration_minutes=120,
        occurrences=4,
        interval_months=3,
        quorum_required=2,
    )
    assert result["created"] == 4 and result["skipped"] == []
    again = governance.schedule_series(
        store,
        ACTOR,
        title_prefix="Board",
        first_starts_at="2026-01-31T18:00:00+00:00",
        duration_minutes=120,
        occurrences=4,
        interval_months=3,
        quorum_required=2,
    )
    assert again["created"] == 0 and len(again["skipped"]) == 4


def test_meeting_list_defer_and_member_update(clinic):
    store = clinic["store"]
    chair, treasurer, _trustee = seed_board(store)
    updated = governance.update_board_member(store, ACTOR, chair["id"], term_ends_on="2028-01-01")
    assert updated["term_ends_on"] == "2028-01-01"
    meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="Board",
        starts_at="2026-02-01T18:00:00+00:00",
        ends_at="2026-02-01T20:00:00+00:00",
        quorum_required=2,
    )
    for member in (chair, treasurer):
        governance.record_attendance(store, ACTOR, meeting["id"], board_member_id=member["id"])
    governance.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    decision = governance.record_decision(
        store,
        ACTOR,
        meeting["id"],
        title="Expand",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-03-01",
    )
    deferred = governance.defer_decision(
        store, ACTOR, decision["id"], due_on="2026-06-01", note="Budget review first"
    )
    assert deferred["status"] == "deferred"
    meetings = governance.list_meetings(store, status="held")
    assert meetings[0]["quorate"] and meetings[0]["decision_count"] == 1
