import pytest

from casebridge import safeguarding
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def test_only_authorised_roles_can_log_or_view(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError):
        safeguarding.log_incident(
            store,
            ACTOR,
            as_staff_id=clinic["attorney"]["id"],
            category="adult_at_risk",
            summary="Concern raised at session",
            reported_on="2026-02-01",
            severity="high",
            due_on="2026-02-05",
        )
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=clinic["supervisor"]["id"],
        category="adult_at_risk",
        summary="Concern raised at session",
        reported_on="2026-02-01",
        severity="high",
        due_on="2026-02-05",
        immediate_action="Separated parties, supervisor informed",
    )
    assert incident["reference"] == "SG-2026-0001"
    assert incident["due_on"] == "2026-02-05"  # the clinic-chosen due date, stored exactly
    with pytest.raises(RuleError):
        safeguarding.get_incident(
            store, ACTOR, incident["id"], as_staff_id=clinic["attorney"]["id"]
        )
    viewed = safeguarding.get_incident(
        store, ACTOR, incident["id"], as_staff_id=clinic["supervisor"]["id"]
    )
    assert viewed["id"] == incident["id"]
    audits = store.conn.execute(
        "SELECT action FROM audit_log WHERE entity = 'safeguarding_incidents' ORDER BY id"
    ).fetchall()
    assert [a["action"] for a in audits] == ["safeguarding.log", "safeguarding.view"]


def test_lifecycle_requires_owner_and_referral_date(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="child",
        summary="Concern",
        reported_on="2026-02-01",
        severity="critical",
        due_on="2026-02-02",
    )
    with pytest.raises(RuleError):  # no owner yet
        safeguarding.transition_incident(
            store, ACTOR, incident["id"], as_staff_id=sup, to_status="triaged"
        )
    safeguarding.transition_incident(
        store, ACTOR, incident["id"], as_staff_id=sup, to_status="triaged", assigned_to=sup
    )
    with pytest.raises(StateError):
        safeguarding.transition_incident(
            store, ACTOR, incident["id"], as_staff_id=sup, to_status="reported", assigned_to=sup
        )
    with pytest.raises(RuleError):  # referred_external without date
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="closed",
            outcome="referred_external",
            closed_on="2026-02-03",
        )
    closed = safeguarding.transition_incident(
        store,
        ACTOR,
        incident["id"],
        as_staff_id=sup,
        to_status="closed",
        outcome="referred_external",
        external_referral_on="2026-02-02",
        closed_on="2026-02-03",
    )
    assert closed["status"] == "closed" and closed["external_referral"] == 1


def test_aggregate_report_has_no_summaries(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="other",
        summary="Sensitive detail",
        reported_on="2026-01-01",
        severity="low",
        due_on="2026-01-10",
    )
    report = safeguarding.safeguarding_report(store, as_of="2026-02-01")
    assert report["overdue_open"] == 1
    assert report["unassigned_open"] == 1
    assert "Sensitive" not in str(report)


def test_escalations_routing_fields_only(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="child",
        summary="Sensitive",
        reported_on="2026-01-01",
        severity="critical",
        due_on="2026-01-05",
    )
    rows = safeguarding.escalations(store, ACTOR, as_staff_id=sup, as_of="2026-02-01")
    assert len(rows) == 1
    assert rows[0]["overdue"] and rows[0]["unassigned"]
    assert "summary" not in rows[0]


def test_assign_incident(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="other",
        summary="Concern",
        reported_on="2026-02-01",
        severity="medium",
        due_on="2026-02-08",
    )
    assigned = safeguarding.assign_incident(
        store, ACTOR, incident["id"], as_staff_id=sup, assigned_to=sup, due_on="2026-02-05"
    )
    assert assigned["assigned_to"] == sup and assigned["due_on"] == "2026-02-05"
    with pytest.raises(RuleError):
        safeguarding.assign_incident(
            store, ACTOR, incident["id"], as_staff_id=sup, assigned_to=clinic["attorney"]["id"]
        )


def test_severity_and_due_date_are_clinic_choices_never_invented(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    # No severity chosen: refused, nothing stored.
    with pytest.raises(TypeError):
        safeguarding.log_incident(
            store,
            ACTOR,
            as_staff_id=sup,
            category="child",
            summary="Concern",
            reported_on="2026-02-01",
            due_on="2026-02-05",
        )
    # Severity chosen but no due date: refused, no invented window.
    with pytest.raises(TypeError):
        safeguarding.log_incident(
            store,
            ACTOR,
            as_staff_id=sup,
            category="child",
            summary="Concern",
            reported_on="2026-02-01",
            severity="high",
        )
    count = store.conn.execute("SELECT COUNT(*) AS n FROM safeguarding_incidents").fetchone()["n"]
    assert count == 0
    # The clinic's own severity and due date are stored exactly, even
    # when they differ from any former built-in window.
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="child",
        summary="Concern",
        reported_on="2026-02-01",
        severity="high",
        due_on="2026-02-09",
    )
    assert incident["severity"] == "high" and incident["due_on"] == "2026-02-09"
