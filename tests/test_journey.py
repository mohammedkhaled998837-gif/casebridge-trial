"""Client journey mapping: maps, touchpoints, pain points, report."""

import pytest

from casebridge import journey
from casebridge.errors import ConflictError, RuleError, StateError
from tests.conftest import ACTOR, make_matter, make_person


def make_map(clinic, **kwargs):
    defaults = {
        "name": "Housing client journey",
        "persona": "Tenant facing eviction",
        "issue_area": "housing",
        "owner_staff_id": clinic["supervisor"]["id"],
        "review_on": "2026-12-01",
        "seed_default_stages": True,
    }
    defaults.update(kwargs)
    return journey.create_map(clinic["store"], ACTOR, **defaults)


def test_map_seed_and_activation(clinic):
    store = clinic["store"]
    journey_map = make_map(clinic)
    shown = journey.show_map(store, journey_map["id"])
    assert len(shown["stages"]) == 6
    assert shown["total_target_days"] == 81
    active = journey.transition_map(
        store, ACTOR, journey_map["id"], to_status="active", on="2026-01-01"
    )
    assert active["status"] == "active"
    with pytest.raises(ConflictError):
        make_map(clinic)
    listed = journey.list_maps(store, status="active")
    assert listed[0]["stage_count"] == 6


def test_map_activation_gates(clinic):
    store = clinic["store"]
    bare = journey.create_map(store, ACTOR, name="Bare map")
    with pytest.raises(RuleError, match="three stages"):
        journey.transition_map(store, ACTOR, bare["id"], to_status="active")
    journey.add_stage(store, ACTOR, map_id=bare["id"], name="one", position=1)
    journey.add_stage(store, ACTOR, map_id=bare["id"], name="two", position=2)
    journey.add_stage(store, ACTOR, map_id=bare["id"], name="four", position=4)
    with pytest.raises(RuleError, match="owner"):
        journey.transition_map(store, ACTOR, bare["id"], to_status="active")
    with pytest.raises(ConflictError):
        journey.add_stage(store, ACTOR, map_id=bare["id"], name="one", position=3)


def test_touchpoints_and_person_journey(clinic):
    store = clinic["store"]
    person, intake, matter = make_matter(clinic)
    journey_map = make_map(clinic)
    stage = journey.show_map(store, journey_map["id"])["stages"][0]
    touch = journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-01-05",
        intake_id=intake["id"],
        stage_id=stage["id"],
        channel="phone",
        wait_days=3,
        friction_score=4,
        outcome="booked screening",
    )
    assert touch["stage_name"] == "first_contact"
    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-01-20",
        matter_id=matter["id"],
        stage_name="advice_session",
        wait_days=10,
        friction_score=2,
    )
    timeline = journey.person_journey(store, person["id"])
    assert len(timeline["touchpoints"]) == 2
    assert timeline["total_wait_days"] == 13
    assert timeline["mean_friction"] == 3.0
    assert timeline["high_friction_touchpoints"] == 1
    assert timeline["matters"][0]["id"] == matter["id"]


def test_touchpoint_guards(clinic):
    store = clinic["store"]
    person, intake, _matter = make_matter(clinic)
    other = make_person(store, name="Other Person")
    with pytest.raises(RuleError, match="different person"):
        journey.record_touchpoint(
            store,
            ACTOR,
            person_id=other["id"],
            occurred_on="2026-01-05",
            intake_id=intake["id"],
            stage_name="screening",
        )
    with pytest.raises(RuleError, match="stage_id or"):
        journey.record_touchpoint(store, ACTOR, person_id=person["id"], occurred_on="2026-01-05")


def test_pain_point_lifecycle(clinic):
    store = clinic["store"]
    journey_map = make_map(clinic)
    stage = journey.show_map(store, journey_map["id"])["stages"][2]
    with pytest.raises(RuleError, match="require an owner"):
        journey.create_pain_point(
            store, ACTOR, map_id=journey_map["id"], title="Long waits", severity="high"
        )
    pain = journey.create_pain_point(
        store,
        ACTOR,
        map_id=journey_map["id"],
        title="Long waits",
        stage_id=stage["id"],
        severity="high",
        evidence_count=12,
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-03-01",
    )
    with pytest.raises(RuleError, match="resolution and evidence"):
        journey.transition_pain_point(store, ACTOR, pain["id"], to_status="resolved")
    journey.transition_pain_point(store, ACTOR, pain["id"], to_status="in_progress")
    resolved = journey.transition_pain_point(
        store,
        ACTOR,
        pain["id"],
        to_status="resolved",
        resolution="Added text updates",
        evidence="waitlist report March",
    )
    assert resolved["status"] == "resolved"
    with pytest.raises(StateError):
        journey.transition_pain_point(store, ACTOR, pain["id"], to_status="open")
    assert journey.list_pain_points(store, status="resolved", map_id=journey_map["id"])


def test_pain_point_stage_mismatch_and_drop(clinic):
    store = clinic["store"]
    first = make_map(clinic)
    second = make_map(clinic, name="Benefits journey", issue_area="benefits")
    stage = journey.show_map(store, first["id"])["stages"][0]
    with pytest.raises(RuleError, match="different journey map"):
        journey.create_pain_point(
            store, ACTOR, map_id=second["id"], title="Mismatch", stage_id=stage["id"]
        )
    pain = journey.create_pain_point(store, ACTOR, map_id=second["id"], title="Duplicate forms")
    with pytest.raises(RuleError, match="recorded reason"):
        journey.transition_pain_point(store, ACTOR, pain["id"], to_status="dropped")
    dropped = journey.transition_pain_point(
        store, ACTOR, pain["id"], to_status="dropped", resolution="Covered by digital project"
    )
    assert dropped["status"] == "dropped"


def test_journey_report(clinic):
    store = clinic["store"]
    person, intake, matter = make_matter(clinic)
    journey_map = make_map(clinic)
    journey.transition_map(store, ACTOR, journey_map["id"], to_status="active", on="2026-01-01")
    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-01-05",
        stage_name="waiting",
        wait_days=40,
        friction_score=5,
    )
    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-02-05",
        stage_name="waiting",
        wait_days=20,
        friction_score=4,
    )
    journey.create_pain_point(
        store,
        ACTOR,
        map_id=journey_map["id"],
        title="Waiting silence",
        severity="critical",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-02-01",
    )
    report = journey.journey_report(store, as_of="2027-01-01")
    assert report["totals"]["touchpoints"] == 2
    waiting = report["by_stage"][0]
    assert waiting["mean_wait_days"] == 30.0
    assert waiting["mean_friction"] == 4.5
    assert report["worst_friction_stages"][0]["stage_name"] == "waiting"
    assert report["derived"]["mean_days_intake_to_matter"] == 1.0
    assert report["overdue_pain_points"][0]["title"] == "Waiting silence"
    assert report["maps_review_overdue"][0]["id"] == journey_map["id"]
    assert intake["id"] and matter["id"]


def test_clone_map_copies_stages_as_draft(clinic):
    store = clinic["store"]
    source = make_map(clinic)
    journey.transition_map(store, ACTOR, source["id"], to_status="active", on="2026-01-01")
    cloned = journey.clone_map(store, ACTOR, source["id"], name="Housing journey v2")
    assert cloned["status"] == "draft"
    shown = journey.show_map(store, cloned["id"])
    assert len(shown["stages"]) == 6
    assert shown["pain_points"] == []
    with pytest.raises(ConflictError):
        journey.clone_map(store, ACTOR, source["id"], name="Housing journey v2")
