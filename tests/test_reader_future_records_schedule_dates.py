"""Future-dated records-schedule steps are refused by name.

Hand calculation: a matter closed 2026-01-15 under a one-month
destroy policy is due 2026-02-15, so one retention item is ready.
Scheduling its destruction batch 17 days ahead is a plan and passes,
but approving or completing that batch 17 days ahead would destroy
the item and issue its certificate today for a step that has not
happened; starting or completing a schedule review 17 days ahead
would likewise apply policy decisions today. Every future step below
must be refused by field name with zero recording (the item stays
retained, the batch stays planned then approved, the review stays
open); the same steps today record exactly once.
"""

from datetime import date, timedelta

import pytest

from casebridge import matters, records_schedule, retention
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def _due_item(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-01-15",
        reason="done",
        force_reason="settled",
        outcome_code="advice_only",
    )
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    retention.generate_schedule(store, ACTOR)
    return retention.list_items(store, record_type="matter", as_of="2026-03-01")[-1]


def test_future_records_schedule_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    item = _due_item(clinic)
    assert item["retain_until"] == "2026-02-15"

    with pytest.raises(ValidationError, match="reviewed_on cannot be in the future"):
        records_schedule.start_schedule_review(store, ACTOR, reviewed_on=future)
    assert records_schedule.list_schedule_reviews(store) == []

    batch = records_schedule.create_batch(
        store, ACTOR, title="Future destruction", scheduled_on=future, method="shredding"
    )
    records_schedule.add_batch_item(
        store, ACTOR, batch_id=batch["id"], retention_item_id=item["id"]
    )
    with pytest.raises(ValidationError, match="approved_on cannot be in the future"):
        records_schedule.approve_batch(
            store,
            ACTOR,
            batch["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            approved_on=future,
        )
    assert retention.get_item(store, item["id"])["status"] == "retained"

    records_schedule.approve_batch(
        store, ACTOR, batch["id"], approved_by_staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        records_schedule.complete_batch(
            store,
            ACTOR,
            batch["id"],
            witness_staff_id=clinic["attorney"]["id"],
            completed_on=future,
        )
    assert retention.get_item(store, item["id"])["status"] == "retained"

    done = records_schedule.complete_batch(
        store, ACTOR, batch["id"], witness_staff_id=clinic["attorney"]["id"]
    )
    assert done["status"] == "completed"
    assert done["completed_on"] == today.isoformat()
    assert done["certificate_ref"].startswith("CB-DEST-")
    assert retention.get_item(store, item["id"])["status"] == "destroyed"

    retention.seed_default_policies(store, ACTOR)
    review = records_schedule.start_schedule_review(store, ACTOR)
    for policy in retention.list_policies(store):
        if policy["active"]:
            records_schedule.record_policy_decision(
                store, ACTOR, review_id=review["id"], record_type=policy["record_type"]
            )
    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        records_schedule.complete_schedule_review(store, ACTOR, review["id"], completed_on=future)
    reviews = records_schedule.list_schedule_reviews(store)
    assert [(r["id"], r["status"]) for r in reviews] == [(review["id"], "open")]

    completed = records_schedule.complete_schedule_review(store, ACTOR, review["id"])
    assert completed["status"] == "completed"
    assert completed["completed_on"] == today.isoformat()
