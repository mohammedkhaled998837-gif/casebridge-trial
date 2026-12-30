"""Workplace safety: reporting, investigation, actions, closure gates."""

import pytest

from casebridge import safety
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _incident(clinic, reference="HS-001", severity="medium", **kwargs):
    return safety.report_incident(
        clinic["store"],
        ACTOR,
        reference=reference,
        description="Wet floor by the entrance, no warning sign",
        occurred_on="2026-01-10",
        reported_on="2026-01-10",
        reported_by_staff_id=clinic["attorney"]["id"],
        severity=severity,
        **kwargs,
    )


def test_report_validation_and_duplicate(clinic):
    store = clinic["store"]
    incident = _incident(clinic)
    assert incident["status"] == "reported" and incident["reference"] == "HS-001"
    with pytest.raises(RuleError):
        _incident(clinic, reference="hs-001")
    with pytest.raises(ValidationError):  # reported before occurred
        safety.report_incident(
            store,
            ACTOR,
            reference="HS-002",
            description="x",
            occurred_on="2026-01-11",
            reported_on="2026-01-10",
            reported_by_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(ValidationError):
        _incident(clinic, reference="HS-003", severity="severe")


def test_investigator_must_not_be_reporter(clinic):
    store = clinic["store"]
    incident = _incident(clinic)
    with pytest.raises(RuleError):
        safety.assign_investigator(
            store, ACTOR, incident["id"], investigator_staff_id=clinic["attorney"]["id"]
        )
    assigned = safety.assign_investigator(
        store, ACTOR, incident["id"], investigator_staff_id=clinic["supervisor"]["id"]
    )
    assert assigned["status"] == "investigating"
    assert assigned["investigator_name"] == "Sue Park"


def test_actions_gate_closure(clinic):
    store = clinic["store"]
    incident = _incident(clinic)
    safety.assign_investigator(
        store, ACTOR, incident["id"], investigator_staff_id=clinic["supervisor"]["id"]
    )
    detail = safety.add_action(
        store,
        ACTOR,
        incident_id=incident["id"],
        title="Buy wet-floor signs",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-01-17",
    )
    assert detail["status"] == "action_plan" and detail["open_actions"] == 1
    with pytest.raises(RuleError):
        safety.transition_incident(
            store, ACTOR, incident["id"], to_status="closed", on="2026-01-12", closure_note="done"
        )
    action_id = detail["actions"][0]["id"]
    detail = safety.complete_action(
        store, ACTOR, action_id, on="2026-01-15", completion_note="signs in place"
    )
    assert detail["open_actions"] == 0
    with pytest.raises(ValidationError):  # closure note required
        safety.transition_incident(
            store, ACTOR, incident["id"], to_status="closed", on="2026-01-16"
        )
    closed = safety.transition_incident(
        store,
        ACTOR,
        incident["id"],
        to_status="closed",
        on="2026-01-16",
        closure_note="signs bought and staff briefed",
    )
    assert closed["status"] == "closed" and closed["days_open"] == 6
    with pytest.raises(StateError):
        safety.add_action(
            store,
            ACTOR,
            incident_id=incident["id"],
            title="late",
            owner_staff_id=clinic["supervisor"]["id"],
            due_on="2026-01-20",
        )


def test_external_report_flag_gates_closure(clinic):
    store = clinic["store"]
    incident = _incident(
        clinic, reference="HS-010", severity="high", kind="injury", external_report_required=True
    )
    assert incident["external_report_outstanding"] is True
    with pytest.raises(RuleError):  # high severity needs investigator
        safety.transition_incident(
            store, ACTOR, incident["id"], to_status="closed", on="2026-01-12", closure_note="minor"
        )
    safety.assign_investigator(
        store, ACTOR, incident["id"], investigator_staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(RuleError):  # external report outstanding
        safety.transition_incident(
            store,
            ACTOR,
            incident["id"],
            to_status="closed",
            on="2026-01-12",
            closure_note="investigated",
        )
    recorded = safety.record_external_report(store, ACTOR, incident["id"], reported_on="2026-01-12")
    assert recorded["external_report_outstanding"] is False
    with pytest.raises(StateError):
        safety.record_external_report(store, ACTOR, incident["id"], reported_on="2026-01-13")
    closed = safety.transition_incident(
        store,
        ACTOR,
        incident["id"],
        to_status="closed",
        on="2026-01-13",
        closure_note="reported and investigated",
    )
    assert closed["status"] == "closed"


def test_external_report_not_flagged(clinic):
    incident = _incident(clinic)
    with pytest.raises(RuleError):
        safety.record_external_report(
            clinic["store"], ACTOR, incident["id"], reported_on="2026-01-11"
        )


def test_report_triage_and_overdue_actions(clinic):
    store = clinic["store"]
    _incident(clinic, reference="HS-020", severity="critical", kind="security")
    incident = _incident(clinic, reference="HS-021", severity="low")
    safety.add_action(
        store,
        ACTOR,
        incident_id=incident["id"],
        title="Fix handrail",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-01-12",
    )
    report = safety.safety_report(
        store,
        as_of="2026-01-20",
        critical_triage_days=2,
        high_triage_days=5,
        medium_triage_days=9,
        low_triage_days=20,
    )
    assert report["totals"]["incidents"] == 2
    assert report["totals"]["triage_overdue"] == 1  # critical, still reported
    assert report["totals"]["overdue_actions"] == 1
    assert report["by_severity"] == {"critical": 1, "low": 1}
    assert safety.list_incidents(store, severity="critical")[0]["reference"] == "HS-020"


def test_triage_targets_are_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    # Critical, reported 2026-01-10; report 2026-01-20 -> age 10 by hand.
    incident = _incident(clinic, reference="HS-TRIAGE", severity="critical")
    assert incident["triage_target_days"] is None
    assert incident["triage_overdue"] is None
    assert not hasattr(safety, "TRIAGE_TARGET_DAYS")
    with pytest.raises(TypeError):
        safety.safety_report(store, as_of="2026-01-20")  # type: ignore[call-arg]
    report = safety.safety_report(
        store,
        as_of="2026-01-20",
        critical_triage_days=2,
        high_triage_days=5,
        medium_triage_days=9,
        low_triage_days=20,
    )
    assert report["triage_targets"] == {"critical": 2, "high": 5, "medium": 9, "low": 20}
    assert report["totals"]["triage_overdue"] == 1
    # Age exactly at the clinic target is not overdue.
    report = safety.safety_report(
        store,
        as_of="2026-01-20",
        critical_triage_days=10,
        high_triage_days=10,
        medium_triage_days=10,
        low_triage_days=10,
    )
    assert report["totals"]["triage_overdue"] == 0
    # All None: not assessed, never the invented 1/3/7/14.
    report = safety.safety_report(
        store,
        as_of="2026-01-20",
        critical_triage_days=None,
        high_triage_days=None,
        medium_triage_days=None,
        low_triage_days=None,
    )
    assert report["triage_targets"] is None
    assert report["totals"]["triage_overdue"] is None
    assert report["triage_overdue"] == []
    # Partial or invalid targets are refused naming the field.
    with pytest.raises(ValidationError, match="low_triage_days"):
        safety.safety_report(
            store,
            as_of="2026-01-20",
            critical_triage_days=2,
            high_triage_days=5,
            medium_triage_days=9,
            low_triage_days=None,
        )
    with pytest.raises(ValidationError, match=r"triage_targets\.critical"):
        safety.safety_report(
            store,
            as_of="2026-01-20",
            critical_triage_days=-1,
            high_triage_days=5,
            medium_triage_days=9,
            low_triage_days=20,
        )
