"""CPD: requirement overlap, verification independence, goals, report."""

import pytest

from casebridge import cpd, intakes
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _requirement(clinic, **kw):
    kw.setdefault("role", "attorney")
    kw.setdefault("title", "2026 attorney CPD")
    kw.setdefault("starts_on", "2026-01-01")
    kw.setdefault("ends_on", "2026-12-31")
    kw.setdefault("required_minutes", 600)
    return cpd.add_requirement(clinic["store"], ACTOR, **kw)


def _activity(clinic, req, **kw):
    kw.setdefault("staff_id", clinic["attorney"]["id"])
    kw.setdefault("title", "Housing update seminar")
    kw.setdefault("occurred_on", "2026-03-10")
    kw.setdefault("minutes", 300)
    kw.setdefault("evidence_ref", "cert-1")
    kw.setdefault("requirement_id", req["id"])
    return cpd.log_activity(clinic["store"], ACTOR, **kw)


def test_requirement_overlap_and_retire(clinic):
    req = _requirement(clinic)
    assert req["staff_total"] == 1 and req["staff_met"] == 0
    with pytest.raises(RuleError):
        _requirement(clinic, title="Overlapping", starts_on="2026-06-01", ends_on="2027-05-31")
    other_role = _requirement(clinic, role="supervisor", title="Supervisor CPD")
    assert other_role["role"] == "supervisor"
    with pytest.raises(ValidationError):
        _requirement(clinic, role="paralegal", ends_on="2026-01-01")
    retired = cpd.retire_requirement(clinic["store"], ACTOR, req["id"], reason="Replaced")
    assert retired["status"] == "retired"
    replacement = _requirement(clinic, title="Replacement")
    assert replacement["status"] == "active"
    with pytest.raises(StateError):
        cpd.retire_requirement(clinic["store"], ACTOR, req["id"], reason="Again")


def test_activity_linking_rules(clinic):
    req = _requirement(clinic)
    with pytest.raises(RuleError):  # supervisor activity against attorney requirement
        _activity(clinic, req, staff_id=clinic["supervisor"]["id"])
    with pytest.raises(RuleError):  # outside period
        _activity(clinic, req, occurred_on="2027-01-05")
    with pytest.raises(ValidationError):
        _activity(clinic, req, minutes=0)
    activity = _activity(clinic, req)
    assert activity["status"] == "logged"
    with pytest.raises(RuleError):  # duplicate session
        _activity(clinic, req)
    unlinked = _activity(clinic, req, title="Reading group", requirement_id=None, minutes=60)
    assert unlinked["requirement_id"] is None


def test_verification_independence_and_progress(clinic):
    req = _requirement(clinic)
    store = clinic["store"]
    activity = _activity(clinic, req)
    with pytest.raises(RuleError):  # attorney is not a verifier role
        cpd.decide_activity(
            store,
            ACTOR,
            activity["id"],
            decision="verified",
            verified_by_staff_id=clinic["attorney"]["id"],
            on="2026-03-12",
        )
    coordinator = intakes.add_staff(
        store, ACTOR, name="Kim Coordinator", role="coordinator", languages="en", capacity=20
    )
    own = cpd.log_activity(
        store,
        ACTOR,
        staff_id=coordinator["id"],
        title="Ops briefing",
        occurred_on="2026-03-11",
        minutes=60,
        evidence_ref="notes",
    )
    with pytest.raises(RuleError):  # self-verification
        cpd.decide_activity(
            store,
            ACTOR,
            own["id"],
            decision="verified",
            verified_by_staff_id=coordinator["id"],
            on="2026-03-12",
        )
    no_evidence = _activity(clinic, req, title="Webinar", evidence_ref="", minutes=120)
    with pytest.raises(RuleError):
        cpd.decide_activity(
            store,
            ACTOR,
            no_evidence["id"],
            decision="verified",
            verified_by_staff_id=clinic["supervisor"]["id"],
            on="2026-03-12",
        )
    with pytest.raises(ValidationError):  # rejection needs a note
        cpd.decide_activity(
            store,
            ACTOR,
            no_evidence["id"],
            decision="rejected",
            verified_by_staff_id=clinic["supervisor"]["id"],
            on="2026-03-12",
        )
    rejected = cpd.decide_activity(
        store,
        ACTOR,
        no_evidence["id"],
        decision="rejected",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-03-12",
        note="No evidence supplied",
    )
    assert rejected["status"] == "rejected"
    verified = cpd.decide_activity(
        store,
        ACTOR,
        activity["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-03-12",
    )
    assert verified["status"] == "verified"
    detail = cpd.list_requirements(store, role="attorney", as_of="2026-06-01")[0]
    progress = detail["staff_progress"][0]
    assert progress["verified_minutes"] == 300
    assert progress["remaining_minutes"] == 300
    assert progress["pct"] == 50.0 and not progress["met"]


def test_goals_and_report(clinic):
    req = _requirement(clinic, required_minutes=300)
    store = clinic["store"]
    activity = _activity(clinic, req)
    cpd.decide_activity(
        store,
        ACTOR,
        activity["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-03-12",
    )
    goal = cpd.add_goal(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Shadow a tribunal hearing",
        due_on="2026-04-01",
        supervisor_staff_id=clinic["supervisor"]["id"],
    )
    with pytest.raises(RuleError):
        cpd.add_goal(
            store,
            ACTOR,
            staff_id=clinic["attorney"]["id"],
            title="Self supervised",
            due_on="2026-05-01",
            supervisor_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(ValidationError):
        cpd.resolve_goal(store, ACTOR, goal["id"], status="achieved")
    report = cpd.cpd_report(store, as_of="2026-04-15")
    assert report["totals"]["staff_met"] == 1
    assert report["totals"]["staff_unmet"] == 0
    assert report["totals"]["overdue_goals"] == 1
    assert report["verified_by_category"][0]["minutes"] == 300
    resolved = cpd.resolve_goal(
        store, ACTOR, goal["id"], status="achieved", evidence="Hearing notes filed", on="2026-04-20"
    )
    assert resolved["status"] == "achieved" and not resolved["overdue"]
    with pytest.raises(StateError):
        cpd.resolve_goal(store, ACTOR, goal["id"], status="missed")
    late = cpd.cpd_report(store, as_of="2027-01-15")
    assert late["totals"]["unmet_after_period_end"] == 0
