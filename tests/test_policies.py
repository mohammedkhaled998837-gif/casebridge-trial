"""Policy register: approval independence, supersede, acknowledgements."""

import pytest

from casebridge import policies
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _policy(clinic, **kw):
    kw.setdefault("code", "OPS-01")
    kw.setdefault("title", "File handling procedure")
    kw.setdefault("owner_staff_id", clinic["attorney"]["id"])
    return policies.add_policy(clinic["store"], ACTOR, **kw)


def _activate(clinic, policy, **kw):
    policies.submit_policy(clinic["store"], ACTOR, policy["id"])
    kw.setdefault("approved_by_staff_id", clinic["supervisor"]["id"])
    kw.setdefault("effective_on", "2026-02-01")
    kw.setdefault("review_due_on", "2027-02-01")
    kw.setdefault("on", "2026-01-20")
    return policies.approve_policy(clinic["store"], ACTOR, policy["id"], **kw)


def test_code_normalised_and_version_unique(clinic):
    policy = _policy(clinic, code="ops-01")
    assert policy["code"] == "OPS-01" and policy["status"] == "draft"
    with pytest.raises(RuleError):
        _policy(clinic)
    with pytest.raises(ValidationError):
        _policy(clinic, code="x")
    newer = _policy(clinic, version_label="2.0")
    assert newer["supersedes_id"] is None  # nothing active yet


def test_approval_rules(clinic):
    policy = _policy(clinic)
    store = clinic["store"]
    with pytest.raises(StateError):  # draft cannot be approved directly
        policies.approve_policy(
            store,
            ACTOR,
            policy["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            effective_on="2026-02-01",
            review_due_on="2027-01-01",
            on="2026-01-20",
        )
    policies.submit_policy(store, ACTOR, policy["id"])
    with pytest.raises(RuleError):  # owner is attorney, not approver role
        policies.approve_policy(
            store,
            ACTOR,
            policy["id"],
            approved_by_staff_id=clinic["attorney"]["id"],
            effective_on="2026-02-01",
            review_due_on="2027-01-01",
            on="2026-01-20",
        )
    with pytest.raises(ValidationError):  # review must follow effective
        policies.approve_policy(
            store,
            ACTOR,
            policy["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            effective_on="2026-02-01",
            review_due_on="2026-02-01",
        )
    active = policies.approve_policy(
        store,
        ACTOR,
        policy["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        effective_on="2026-02-01",
        review_due_on="2026-03-01",
        on="2026-01-20",
    )
    assert active["status"] == "active"
    report = policies.policies_report(store, as_of="2026-03-05")
    assert report["totals"]["review_overdue"] == 1


def test_new_version_supersedes_active(clinic):
    first = _activate(clinic, _policy(clinic))
    second = _policy(clinic, version_label="2.0", title="File handling v2")
    assert second["supersedes_id"] == first["id"]
    _activate(
        clinic, second, effective_on="2026-06-01", review_due_on="2027-06-01", on="2026-05-20"
    )
    listed = {p["version_label"]: p for p in policies.list_policies(clinic["store"])}
    assert listed["1.0"]["status"] == "superseded"
    assert listed["2.0"]["status"] == "active"
    with pytest.raises(StateError):  # superseded collects no acknowledgements
        policies.acknowledge_policy(
            clinic["store"], ACTOR, first["id"], staff_id=clinic["attorney"]["id"], on="2026-06-02"
        )


def test_acknowledgement_coverage_and_review(clinic):
    policy = _activate(clinic, _policy(clinic))
    store = clinic["store"]
    with pytest.raises(RuleError):  # before effective date
        policies.acknowledge_policy(
            store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on="2026-01-25"
        )
    acked = policies.acknowledge_policy(
        store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on="2026-02-02"
    )
    assert acked["acknowledged_count"] == 1
    assert acked["active_staff_count"] == 2
    assert acked["acknowledgement_pct"] == 50.0
    assert acked["outstanding_staff_ids"] == [clinic["supervisor"]["id"]]
    with pytest.raises(RuleError):
        policies.acknowledge_policy(
            store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on="2026-02-03"
        )
    report = policies.policies_report(store, as_of="2026-02-10")
    assert report["totals"]["active_with_outstanding_acknowledgements"] == 1
    reviewed = policies.record_review(
        store, ACTOR, policy["id"], review_due_on="2028-02-01", on="2026-12-15"
    )
    assert reviewed["review_due_on"] == "2028-02-01"
    retired = policies.retire_policy(store, ACTOR, policy["id"], reason="Replaced by OPS-02")
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        policies.record_review(store, ACTOR, policy["id"], review_due_on="2029-01-01")
