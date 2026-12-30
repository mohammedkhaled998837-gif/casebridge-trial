import pytest

from casebridge import matters, records_log, records_schedule, retention
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, make_matter


def _due_item(clinic, name="Sam Lee"):
    store = clinic["store"]
    _, _, matter = make_matter(clinic, name=name)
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


def test_schedule_review_applies_amend_and_retire(clinic):
    store = clinic["store"]
    retention.seed_default_policies(store, ACTOR)
    review = records_schedule.start_schedule_review(
        store, ACTOR, reviewed_on="2026-02-01", reviewer_staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(RuleError, match="already open"):
        records_schedule.start_schedule_review(store, ACTOR)
    records_schedule.record_policy_decision(
        store, ACTOR, review_id=review["id"], record_type="matter", decision="keep"
    )
    with pytest.raises(RuleError, match="awaiting a decision"):
        records_schedule.complete_schedule_review(store, ACTOR, review["id"])
    with pytest.raises(RuleError, match="must change"):
        records_schedule.record_policy_decision(
            store,
            ACTOR,
            review_id=review["id"],
            record_type="intake",
            decision="amend",
            rationale="shorter",
        )
    records_schedule.record_policy_decision(
        store,
        ACTOR,
        review_id=review["id"],
        record_type="intake",
        decision="amend",
        rationale="declined intakes held too long",
        new_retain_months=12,
    )
    records_schedule.record_policy_decision(
        store, ACTOR, review_id=review["id"], record_type="document", decision="keep"
    )
    records_schedule.record_policy_decision(
        store,
        ACTOR,
        review_id=review["id"],
        record_type="referral",
        decision="retire",
        rationale="referrals covered by matter policy",
    )
    done = records_schedule.complete_schedule_review(
        store, ACTOR, review["id"], completed_on="2026-02-10"
    )
    assert done["next_review_on"] == "2027-02-10"
    policies = {p["record_type"]: p for p in retention.list_policies(store)}
    assert policies["intake"]["retain_months"] == 12
    assert policies["referral"]["active"] == 0


def test_destruction_batch_certificate_and_witness(clinic):
    store = clinic["store"]
    item = _due_item(clinic)
    batch = records_schedule.create_batch(
        store, ACTOR, title="Q1 destruction", scheduled_on="2026-03-01", method="shredding"
    )
    records_schedule.add_batch_item(
        store, ACTOR, batch_id=batch["id"], retention_item_id=item["id"]
    )
    with pytest.raises(StateError, match="not approved"):
        records_schedule.complete_batch(
            store, ACTOR, batch["id"], witness_staff_id=clinic["attorney"]["id"]
        )
    records_schedule.approve_batch(
        store,
        ACTOR,
        batch["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        approved_on="2026-02-20",
    )
    with pytest.raises(RuleError, match="witness must not be the approver"):
        records_schedule.complete_batch(
            store,
            ACTOR,
            batch["id"],
            witness_staff_id=clinic["supervisor"]["id"],
            completed_on="2026-03-01",
        )
    done = records_schedule.complete_batch(
        store,
        ACTOR,
        batch["id"],
        witness_staff_id=clinic["attorney"]["id"],
        completed_on="2026-03-01",
    )
    assert done["certificate_ref"].startswith("CB-DEST-")
    assert retention.get_item(store, item["id"])["status"] == "destroyed"
    verified = records_log.verify_certificate(store, batch["id"])
    assert verified["valid"] is True and verified["items"] == 1
    log = records_log.list_destruction_log(store, batch_id=batch["id"])
    assert log[0]["witness_staff_id"] == clinic["attorney"]["id"]


def test_hold_after_approval_blocks_until_excluded(clinic):
    store = clinic["store"]
    item = _due_item(clinic)
    batch = records_schedule.create_batch(
        store, ACTOR, title="Batch", scheduled_on="2026-03-01", method="shredding"
    )
    batch_item = records_schedule.add_batch_item(
        store, ACTOR, batch_id=batch["id"], retention_item_id=item["id"]
    )
    records_schedule.approve_batch(
        store, ACTOR, batch["id"], approved_by_staff_id=clinic["supervisor"]["id"]
    )
    retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="litigation",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-02-25",
    )
    with pytest.raises(RuleError, match="legal hold"):
        records_schedule.complete_batch(
            store,
            ACTOR,
            batch["id"],
            witness_staff_id=clinic["attorney"]["id"],
            completed_on="2026-03-01",
        )
    records_schedule.exclude_batch_item(store, ACTOR, batch_item["id"], reason="on hold")
    with pytest.raises(RuleError, match="no pending items"):
        records_schedule.complete_batch(
            store,
            ACTOR,
            batch["id"],
            witness_staff_id=clinic["attorney"]["id"],
            completed_on="2026-03-01",
        )


def test_batch_rejects_not_due_and_double_booking(clinic):
    store = clinic["store"]
    item = _due_item(clinic)
    early = records_schedule.create_batch(
        store, ACTOR, title="Early", scheduled_on="2026-02-01", method="shredding"
    )
    with pytest.raises(RuleError, match="after the batch date"):
        records_schedule.add_batch_item(
            store, ACTOR, batch_id=early["id"], retention_item_id=item["id"]
        )
    batch = records_schedule.create_batch(
        store, ACTOR, title="B1", scheduled_on="2026-03-01", method="shredding"
    )
    records_schedule.add_batch_item(
        store, ACTOR, batch_id=batch["id"], retention_item_id=item["id"]
    )
    other = records_schedule.create_batch(
        store, ACTOR, title="B2", scheduled_on="2026-03-02", method="shredding"
    )
    with pytest.raises(RuleError, match="already in batch"):
        records_schedule.add_batch_item(
            store, ACTOR, batch_id=other["id"], retention_item_id=item["id"]
        )


def test_backfill_forecast_and_report(clinic):
    store = clinic["store"]
    item = _due_item(clinic)
    retention.destroy_item(
        store,
        ACTOR,
        item["id"],
        destroyed_on="2026-03-01",
        method="shredding",
        approved_by=clinic["supervisor"]["id"],
    )
    assert records_log.backfill_destruction_log(store, ACTOR)["backfilled"] == 1
    assert records_log.backfill_destruction_log(store, ACTOR)["backfilled"] == 0
    report = records_log.records_report(store, as_of="2026-03-15")
    assert report["destruction_log"]["total"] == 1
    assert report["schedule_review"]["never_reviewed"] is True
    forecast = records_log.retention_forecast(store, as_of="2026-03-15", months=6)
    assert forecast["overdue_now"] == 0
