"""Volunteer pipeline, training gates, supervision and hours."""

import pytest

from casebridge import volunteers
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _applicant(clinic, name="Vera Vol", **kwargs):
    return volunteers.add_volunteer(
        clinic["store"],
        ACTOR,
        full_name=name,
        applied_on="2026-01-02",
        languages="en,es",
        skills="housing,benefits",
        source="community fair",
        **kwargs,
    )


def _train_all(clinic, volunteer_id, completed="2026-01-10", valid_months=24):
    for kind in ("induction", "safeguarding", "confidentiality"):
        volunteers.record_training(
            clinic["store"],
            ACTOR,
            volunteer_id,
            kind=kind,
            course=f"{kind} basics",
            completed_on=completed,
            valid_months=valid_months,
        )


def _activate(clinic, volunteer_id, on="2026-01-15"):
    store = clinic["store"]
    volunteers.transition_volunteer(store, ACTOR, volunteer_id, to_status="screening", on=on)
    volunteers.transition_volunteer(store, ACTOR, volunteer_id, to_status="training", on=on)
    return volunteers.transition_volunteer(
        store,
        ACTOR,
        volunteer_id,
        to_status="active",
        on=on,
        supervisor_id=clinic["supervisor"]["id"],
    )


def test_pipeline_and_activation_gate(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    assert vol["status"] == "applicant"
    assert vol["skill_list"] == ["benefits", "housing"]
    with pytest.raises(StateError):
        volunteers.transition_volunteer(
            store, ACTOR, vol["id"], to_status="active", on="2026-01-03"
        )
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="screening", on="2026-01-03")
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="training", on="2026-01-04")
    with pytest.raises(RuleError, match="supervisor"):
        volunteers.transition_volunteer(
            store, ACTOR, vol["id"], to_status="active", on="2026-01-05"
        )
    volunteers.assign_supervisor(store, ACTOR, vol["id"], supervisor_id=clinic["supervisor"]["id"])
    with pytest.raises(RuleError, match="training incomplete"):
        volunteers.transition_volunteer(
            store, ACTOR, vol["id"], to_status="active", on="2026-01-05"
        )
    _train_all(clinic, vol["id"])
    active = volunteers.transition_volunteer(
        store, ACTOR, vol["id"], to_status="active", on="2026-01-15"
    )
    assert active["started_on"] == "2026-01-15"
    assert active["training"]["ready"] is True


def test_duplicate_and_exit_rules(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    with pytest.raises(RuleError, match="already in pipeline"):
        _applicant(clinic, name="Vera  Vol")
    with pytest.raises(ValidationError, match="reason is required"):
        volunteers.transition_volunteer(
            store, ACTOR, vol["id"], to_status="exited", on="2026-02-01"
        )
    exited = volunteers.transition_volunteer(
        store, ACTOR, vol["id"], to_status="exited", on="2026-02-01", reason="moved away"
    )
    assert exited["exited_on"] == "2026-02-01"
    # A former volunteer may reapply.
    again = _applicant(clinic)
    assert again["id"] != vol["id"]


def test_training_expiry_blocks_activation(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    _train_all(clinic, vol["id"], completed="2024-01-10", valid_months=12)
    detail = volunteers.get_volunteer(store, vol["id"], as_of="2026-01-01")
    assert detail["training"]["ready"] is False
    assert set(detail["training"]["expired"]) == {"induction", "safeguarding", "confidentiality"}
    trainings = volunteers.list_trainings(
        store, volunteer_id=vol["id"], expiring_before="2026-01-01", as_of="2026-01-01"
    )
    assert len(trainings) == 3 and all(t["expired"] for t in trainings)


def test_scheduled_training_completion(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    scheduled = volunteers.schedule_training(
        store,
        ACTOR,
        vol["id"],
        kind="induction",
        course="Welcome",
        scheduled_on="2026-01-20",
        trainer_id=clinic["attorney"]["id"],
    )
    with pytest.raises(ValidationError, match="before scheduled_on"):
        volunteers.complete_training(
            store, ACTOR, scheduled["id"], completed_on="2026-01-19", valid_months=1
        )
    done = volunteers.complete_training(
        store, ACTOR, scheduled["id"], completed_on="2026-01-31", valid_months=1
    )
    assert done["expires_on"] == "2026-02-28"  # clamped month end
    with pytest.raises(StateError):
        volunteers.complete_training(
            store, ACTOR, scheduled["id"], completed_on="2026-02-01", valid_months=1
        )


def test_supervision_and_hours(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    _train_all(clinic, vol["id"])
    _activate(clinic, vol["id"])
    sup = volunteers.record_supervision(
        store,
        ACTOR,
        vol["id"],
        supervisor_id=clinic["supervisor"]["id"],
        held_on="2026-02-01",
        outcome="action_needed",
        interval_days=30,
    )
    assert sup["next_due_on"] == "2026-03-03"
    volunteers.log_hours(
        store, ACTOR, vol["id"], worked_on="2026-02-03", minutes=180, activity="intake desk"
    )
    volunteers.log_hours(
        store, ACTOR, vol["id"], worked_on="2026-02-10", minutes=90, activity="filing"
    )
    detail = volunteers.get_volunteer(store, vol["id"], as_of="2026-03-10")
    assert detail["total_hours"] == 4.5
    assert detail["supervision_overdue"] is True
    with pytest.raises(RuleError, match="24 hours"):
        volunteers.log_hours(
            store, ACTOR, vol["id"], worked_on="2026-02-03", minutes=22 * 60, activity="marathon"
        )


def test_volunteer_report(clinic):
    store = clinic["store"]
    vol = _applicant(clinic)
    _train_all(clinic, vol["id"], valid_months=2)  # expires 2026-03-10
    _activate(clinic, vol["id"])
    volunteers.log_hours(
        store, ACTOR, vol["id"], worked_on="2026-02-03", minutes=120, activity="intake desk"
    )
    _applicant(clinic, name="New Person")
    report = volunteers.volunteer_report(store, as_of="2026-02-15", since="2026-02-01")
    assert report["by_status"] == {"active": 1, "applicant": 1}
    assert report["hours_in_period"] == 2.0
    assert len(report["training_expiring_60d"]) == 3
    assert report["active_without_supervision"][0]["full_name"] == "Vera Vol"
    assert report["pipeline_waiting_days"]


def test_list_filters(clinic):
    _applicant(clinic)
    _applicant(clinic, name="Housing Only")
    store = clinic["store"]
    assert len(volunteers.list_volunteers(store, status="applicant")) == 2
    assert len(volunteers.list_volunteers(store, skill="housing")) == 2
    assert volunteers.list_volunteers(store, skill="family") == []


def test_coverage_report(clinic):
    store = clinic["store"]
    vol = _applicant(clinic, hours_per_week=6)
    _train_all(clinic, vol["id"])
    _activate(clinic, vol["id"])
    report = volunteers.coverage_report(store, as_of="2026-02-01")
    assert report["active_volunteers"] == 1
    assert report["ready_volunteers"] == 1
    assert report["by_skill"]["housing"] == {"active": 1, "ready": 1}
    assert "family" in report["skills_without_ready_cover"]
    assert report["by_language"]["es"]["ready"] == 1
    assert report["weekly_hours_capacity"] == 6
    assert report["supervisor_caseloads"][0]["active_volunteers"] == 1


def test_update_volunteer(clinic):
    vol = _applicant(clinic)
    updated = volunteers.update_volunteer(
        clinic["store"], ACTOR, vol["id"], languages="en,pt", skills="family", hours_per_week=8
    )
    assert updated["language_list"] == ["en", "pt"]
    assert updated["skill_list"] == ["family"]
    assert updated["hours_per_week"] == 8
