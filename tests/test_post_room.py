"""Post room: franking balance, tracked services, outcomes, privacy."""

import pytest

from casebridge import post_room
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _dispatch(clinic, **overrides):
    kwargs = {
        "code": "M1",
        "prepared_by_staff_id": clinic["attorney"]["id"],
        "service": "standard",
        "postage_cents": 150,
        "expected_delivery_on": "2026-12-05",
    }
    kwargs.update(overrides)
    return post_room.prepare_dispatch(clinic["store"], ACTOR, **kwargs)


def test_franking_balance_never_negative(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    top = post_room.top_up_franking(
        store, ACTOR, topped_up_by_staff_id=staff, amount_cents=200, topped_up_on="2026-12-01"
    )
    assert top["balance_cents"] == 200
    dispatch = _dispatch(clinic, service="franked")
    post_room.send_dispatch(store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on="2026-12-02")
    assert post_room.post_report(store)["franking_balance_cents"] == 50
    pricey = _dispatch(clinic, code="M2", service="franked", postage_cents=100)
    with pytest.raises(RuleError):
        post_room.send_dispatch(store, ACTOR, pricey["id"], sent_by_staff_id=staff, on="2026-12-02")


def test_tracked_service_needs_tracking_ref(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    dispatch = _dispatch(clinic, service="courier")
    with pytest.raises(ValidationError):
        post_room.send_dispatch(
            store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on="2026-12-02"
        )
    sent = post_room.send_dispatch(
        store,
        ACTOR,
        dispatch["id"],
        sent_by_staff_id=staff,
        on="2026-12-02",
        tracking_ref="TRACK-SECRET",
    )
    assert sent["status"] == "sent"
    report = post_room.post_report(store, as_of="2026-12-06")
    assert report["totals"]["delivery_overdue"] == 1
    assert "TRACK-SECRET" not in str(report)


def test_outcomes_and_reasons(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    dispatch = _dispatch(clinic)
    with pytest.raises(StateError):
        post_room.record_outcome(store, ACTOR, dispatch["id"], outcome="delivered")
    post_room.send_dispatch(store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on="2026-12-02")
    with pytest.raises(ValidationError):
        post_room.record_outcome(store, ACTOR, dispatch["id"], outcome="returned", on="2026-12-04")
    returned = post_room.record_outcome(
        store, ACTOR, dispatch["id"], outcome="returned", on="2026-12-04", reason="addressee moved"
    )
    assert returned["status"] == "returned"
    assert "addressee moved" not in str(post_room.post_report(store))


def test_cancel_only_prepared_and_duplicate_code(clinic):
    store = clinic["store"]
    dispatch = _dispatch(clinic)
    with pytest.raises(RuleError):
        _dispatch(clinic)
    cancelled = post_room.cancel_dispatch(store, ACTOR, dispatch["id"], reason="sent by email")
    assert cancelled["status"] == "cancelled"
    report = post_room.post_report(store)
    assert report["totals"]["postage_cents"] == 0


def test_postage_and_credits_keep_their_month(clinic, desk_on):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    desk_on("2026-11-30")
    post_room.top_up_franking(store, ACTOR, topped_up_by_staff_id=staff, amount_cents=200)
    dispatch = _dispatch(clinic, service="franked")
    before = post_room.post_report(store)
    assert not before["delivery_overdue"] and before["franking_balance_cents"] == 200
    desk_on("2026-12-02")
    post_room.send_dispatch(store, ACTOR, dispatch["id"], sent_by_staff_id=staff)
    desk_on("2026-12-11")
    post_room.top_up_franking(store, ACTOR, topped_up_by_staff_id=staff, amount_cents=100)
    post_room.record_outcome(store, ACTOR, dispatch["id"], outcome="returned", reason="Undelivered")
    assert post_room.post_report(store, as_of="2026-11-30") == before
    pending = post_room.post_report(store, as_of="2026-12-10")
    assert pending["franking_balance_cents"] == 50 and len(pending["delivery_overdue"]) == 1
    assert post_room.post_report(store)["franking_balance_cents"] == 150
