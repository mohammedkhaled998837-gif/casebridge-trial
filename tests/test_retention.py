"""Retention policies, schedule generation, holds and disposition."""

from datetime import date

import pytest

from casebridge import intakes, matters, retention
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, assert_private_file_mode, make_matter, make_person


def _closed_matter(clinic, closed_on="2026-01-31"):
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        clinic["store"],
        ACTOR,
        matter["id"],
        closed_on=closed_on,
        reason="work complete",
        force_reason="documents settled verbally",
        outcome_code="advice_only",
    )
    return matter


def test_add_months_clamping():
    assert retention.add_months(date(2020, 1, 31), 1) == date(2020, 2, 29)
    assert retention.add_months(date(2021, 1, 31), 13) == date(2022, 2, 28)
    assert retention.add_months(date(2020, 1, 31), 84) == date(2027, 1, 31)


def test_seed_and_generate_schedule(clinic):
    store = clinic["store"]
    matter = _closed_matter(clinic)
    seeded = retention.seed_default_policies(store, ACTOR)
    assert seeded["count"] == 4
    assert retention.seed_default_policies(store, ACTOR)["count"] == 0
    result = retention.generate_schedule(store, ACTOR)
    assert result["created"] >= 1
    # Idempotent.
    assert retention.generate_schedule(store, ACTOR)["created"] == 0
    items = retention.list_items(store, record_type="matter")
    assert len(items) == 1
    assert items[0]["entity_id"] == matter["id"]
    assert items[0]["trigger_on"] == "2026-01-31"
    assert items[0]["retain_until"] == "2033-01-31"  # 84 months
    assert items[0]["policy_action"] == "destroy"


def test_declined_intake_scheduled(clinic):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="family",
        summary="Needs help",
        received_on="2026-01-05",
    )
    intakes.decline_intake(store, ACTOR, intake["id"], reason="outside scope")
    retention.set_policy(store, ACTOR, record_type="intake", retain_months=24, action="destroy")
    result = retention.generate_schedule(store, ACTOR)
    assert result["created"] == 1
    assert set(result["skipped_no_policy"]) == {"matter", "document", "referral"}
    item = retention.list_items(store, record_type="intake")[0]
    assert item["entity_label"] == "family intake"


def test_legal_hold_blocks_archive_and_destroy(clinic):
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-01-15")
    retention.seed_default_policies(store, ACTOR)
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter", as_of="2026-03-01")[0]
    assert item["due"] is True  # retain until 2026-02-15
    held = retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="audit request",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-03-02",
    )
    assert held["legal_hold"] is True
    with pytest.raises(RuleError, match="legal hold"):
        retention.archive_item(store, ACTOR, item["id"], archived_on="2026-03-03")
    with pytest.raises(RuleError, match="legal hold"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on="2026-03-03",
            method="shredding",
            approved_by=clinic["supervisor"]["id"],
        )
    report = retention.retention_report(store, as_of="2026-03-10", within_days=90)
    assert report["due_now"] == []  # held items are not due for action
    assert len(report["on_legal_hold"]) == 1
    retention.release_hold(
        store, ACTOR, item["id"], reason="audit complete", released_on="2026-04-01"
    )
    destroyed = retention.destroy_item(
        store,
        ACTOR,
        item["id"],
        destroyed_on="2026-04-02",
        method="cross-cut shredding",
        approved_by=clinic["supervisor"]["id"],
    )
    assert destroyed["status"] == "destroyed"
    with pytest.raises(StateError, match="already destroyed"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on="2026-04-03",
            method="shredding",
            approved_by=clinic["supervisor"]["id"],
        )


def test_destroy_before_retention_refused_and_extend(clinic):
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-06-01")
    retention.seed_default_policies(store, ACTOR)
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter")[0]
    with pytest.raises(RuleError, match="retention runs until 2033-06-01"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on="2026-01-01",
            method="shredding",
            approved_by=clinic["supervisor"]["id"],
        )
    with pytest.raises(ValidationError, match="after the current date"):
        retention.extend_retention(
            store, ACTOR, item["id"], retain_until="2032-01-01", reason="review"
        )
    extended = retention.extend_retention(
        store, ACTOR, item["id"], retain_until="2035-06-01", reason="funder audit cycle"
    )
    assert extended["retain_until"] == "2035-06-01"
    archived = retention.archive_item(store, ACTOR, item["id"], archived_on="2026-07-05")
    assert archived["status"] == "archived"


def test_early_archive_hold_and_due(clinic):
    """Archiving early ends neither hold rights nor the due date."""
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-03-10")
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=6, action="destroy")
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter", as_of="2026-03-10")[0]
    assert item["retain_until"] == "2026-09-10"  # 6 months by hand
    archived = retention.archive_item(store, ACTOR, item["id"], archived_on="2026-04-01")
    assert archived["status"] == "archived"
    assert retention.get_item(store, item["id"], as_of="2026-04-01")["due"] is False
    held = retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="court order",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-05-01",
    )
    assert held["legal_hold"] is True
    with pytest.raises(RuleError, match="legal hold"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on="2026-10-01",
            method="shredding",
            approved_by=clinic["supervisor"]["id"],
        )
    report = retention.retention_report(store, as_of="2026-10-01", within_days=30)
    assert report["due_now"] == []  # held items are not due for action
    assert len(report["on_legal_hold"]) == 1
    retention.release_hold(
        store, ACTOR, item["id"], reason="order lifted", released_on="2026-10-02"
    )
    later = retention.get_item(store, item["id"], as_of="2026-10-03")
    assert later["due"] is True  # early archive must not hide the due date
    report = retention.retention_report(store, as_of="2026-10-03", within_days=30)
    assert [entry["id"] for entry in report["due_now"]] == [item["id"]]
    before = retention.retention_report(store, as_of="2026-09-01", within_days=30)
    assert before["due_within_window"] == 1
    with pytest.raises(RuleError, match="retention runs until 2026-09-10"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on="2026-09-01",
            method="shredding",
            approved_by=clinic["supervisor"]["id"],
        )
    destroyed = retention.destroy_item(
        store,
        ACTOR,
        item["id"],
        destroyed_on="2026-10-04",
        method="cross-cut shredding",
        approved_by=clinic["supervisor"]["id"],
    )
    assert destroyed["status"] == "destroyed"
    assert retention.get_item(store, item["id"], as_of="2026-10-05")["due"] is False
    with pytest.raises(StateError, match="destroyed"):
        retention.place_hold(
            store,
            ACTOR,
            item["id"],
            reason="too late",
            placed_by=clinic["supervisor"]["id"],
            placed_on="2026-10-05",
        )


def test_archive_policy_archived_item_not_due(clinic):
    """Policy action archive + already archived = disposition done."""
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-03-10")
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=6, action="archive")
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter")[0]
    retention.archive_item(store, ACTOR, item["id"], archived_on="2026-04-01")
    assert retention.get_item(store, item["id"], as_of="2026-10-01")["due"] is False
    report = retention.retention_report(store, as_of="2026-10-01", within_days=30)
    assert report["due_now"] == []


def test_policy_change_recalculate(clinic):
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-01-31")
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=84)
    retention.generate_schedule(store, ACTOR)
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=120)
    # Without recalculate the item keeps its original date.
    assert retention.generate_schedule(store, ACTOR)["recalculated"] == 0
    result = retention.generate_schedule(store, ACTOR, recalculate=True)
    assert result["recalculated"] == 1
    item = retention.list_items(store, record_type="matter")[0]
    assert item["retain_until"] == "2036-01-31"


def test_retention_csv_export(clinic, tmp_path):
    store = clinic["store"]
    _closed_matter(clinic, closed_on="2026-01-15")
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    retention.generate_schedule(store, ACTOR)
    out = tmp_path / "retention.csv"
    result = retention.write_retention_csv(store, str(out), as_of="2026-03-01", due_only=True)
    assert result["rows"] == 1
    text = out.read_text(encoding="utf-8")
    assert "matter" in text and "2026-02-15" in text
    assert_private_file_mode(out)
    item = retention.list_items(store, record_type="matter")[0]
    retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="audit",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-03-02",
    )
    due = retention.write_retention_csv(store, str(out), as_of="2026-03-03", due_only=True)
    assert due["rows"] == 0
