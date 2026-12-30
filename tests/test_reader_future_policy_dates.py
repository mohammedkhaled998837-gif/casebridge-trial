"""Future-dated policy steps are refused by name (money-seven case 3).

Hand calculation, relative to today: approving 17 days ahead must
leave the policy in_review. Approving today with review due in
365 days makes it active with that due date. A future
acknowledgement, review and retirement must record nothing: still
active, 0 acknowledgements, due date unchanged. Acknowledging
today by 1 of 2 active staff is exactly 50.0%; reviewing today
moves the due date to today + 730 days; retiring today retires it.
Effective and review due dates are plans and may lie ahead.
"""

from datetime import date, timedelta

import pytest

from casebridge import policies
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_policy_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    due = (today + timedelta(days=365)).isoformat()
    policy = policies.add_policy(
        store,
        ACTOR,
        code="OPS-01",
        title="File handling procedure",
        owner_staff_id=clinic["attorney"]["id"],
    )
    policies.submit_policy(store, ACTOR, policy["id"])
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        policies.approve_policy(
            store,
            ACTOR,
            policy["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            effective_on=future,
            review_due_on=due,
            on=future,
        )
    listed = policies.list_policies(store)
    assert [p["status"] for p in listed] == ["in_review"]

    active = policies.approve_policy(
        store,
        ACTOR,
        policy["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        effective_on=today.isoformat(),
        review_due_on=due,
        on=today.isoformat(),
    )
    assert active["status"] == "active"
    assert active["review_due_on"] == due
    assert active["acknowledged_count"] == 0

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        policies.acknowledge_policy(
            store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on=future
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        policies.record_review(
            store,
            ACTOR,
            policy["id"],
            review_due_on=(today + timedelta(days=730)).isoformat(),
            on=future,
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        policies.retire_policy(store, ACTOR, policy["id"], reason="Replaced", on=future)
    listed = policies.list_policies(store)
    assert listed[0]["status"] == "active"
    assert listed[0]["acknowledged_count"] == 0
    assert listed[0]["review_due_on"] == due

    acked = policies.acknowledge_policy(
        store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on=today.isoformat()
    )
    assert acked["acknowledged_count"] == 1
    assert acked["acknowledgement_pct"] == 50.0
    reviewed = policies.record_review(
        store,
        ACTOR,
        policy["id"],
        review_due_on=(today + timedelta(days=730)).isoformat(),
        on=today.isoformat(),
    )
    assert reviewed["review_due_on"] == (today + timedelta(days=730)).isoformat()
    retired = policies.retire_policy(
        store, ACTOR, policy["id"], reason="Replaced", on=today.isoformat()
    )
    assert retired["status"] == "retired"
