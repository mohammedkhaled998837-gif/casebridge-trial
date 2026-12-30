"""Schema v6 transfer: round-trip and pre-v6 bundle import."""

import copy

from casebridge import governance, outreach, qa, safeguarding, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter


def _seed_outreach_governance(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    location = outreach.add_location(store, ACTOR, name="Riverside Hall", area="North")
    outreach.schedule_visit(
        store,
        ACTOR,
        location_id=location["id"],
        title="Mobile clinic",
        starts_at="2026-02-01T09:00:00+00:00",
        ends_at="2026-02-01T12:00:00+00:00",
        max_visit_hours=12,
    )
    qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-02-03",
    )
    safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=clinic["supervisor"]["id"],
        category="other",
        summary="Concern",
        reported_on="2026-02-01",
        severity="medium",
        due_on="2026-02-08",
    )
    chair = governance.add_board_member(
        store, ACTOR, full_name="Pat Chair", role="chair", appointed_on="2025-01-01"
    )
    meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="Board",
        starts_at="2026-02-10T18:00:00+00:00",
        ends_at="2026-02-10T20:00:00+00:00",
        quorum_required=1,
    )
    governance.record_attendance(store, ACTOR, meeting["id"], board_member_id=chair["id"])
    governance.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    governance.record_decision(
        store,
        ACTOR,
        meeting["id"],
        title="Expand outreach",
        owner_staff_id=clinic["supervisor"]["id"],
    )


def test_v6_round_trip(clinic, tmp_path):
    _seed_outreach_governance(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    target = Store(tmp_path / "imported.db")
    try:
        result = transfer.import_bundle(target, ACTOR, copy.deepcopy(bundle))
        assert result["counts"]["outreach_visits"] == 1
        assert result["counts"]["qa_review_items"] == len(qa.DEFAULT_CHECKLIST)
        assert result["counts"]["safeguarding_incidents"] == 1
        assert result["counts"]["governance_decisions"] == 1
        assert governance.list_decisions(target)[0]["title"] == "Expand outreach"
    finally:
        target.close()


def test_v5_bundle_still_imports(clinic, tmp_path):
    _seed_outreach_governance(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 5
    for table in (
        "outreach_locations",
        "outreach_visits",
        "qa_reviews",
        "qa_review_items",
        "qa_actions",
        "safeguarding_incidents",
        "board_members",
        "governance_meetings",
        "meeting_attendance",
        "governance_decisions",
    ):
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["counts"]["outreach_locations"] == 0
        assert result["counts"]["matters"] == 1
    finally:
        target.close()
