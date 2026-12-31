"""Duty rota: periods, shifts, rest rules, swaps, coverage."""

import pytest

from casebridge import intakes, rota
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _period(store, code="JAN26", starts="2026-01-05", ends="2026-01-06", required=1):
    return rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code=code,
        title="January duty",
        starts_on=starts,
        ends_on=ends,
        required_per_day=required,
    )


def _shift(store, period_id, staff_id, day="2026-01-05", start=540, end=1020):
    return rota.add_shift(
        store,
        ACTOR,
        max_shift_minutes=960,
        period_id=period_id,
        staff_id=staff_id,
        shift_date=day,
        start_minute=start,
        end_minute=end,
    )


def _published(clinic):
    store = clinic["store"]
    period = _period(store)
    _shift(store, period["id"], clinic["attorney"]["id"], "2026-01-05")
    _shift(store, period["id"], clinic["attorney"]["id"], "2026-01-06")
    rota.transition_period(store, ACTOR, period["id"], to_status="published", on="2026-01-02")
    return period


def test_period_validation_and_overlap(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        _period(store, starts="2026-01-06", ends="2026-01-05")
    with pytest.raises(ValidationError):
        _period(store, starts="2026-01-01", ends="2026-06-01")
    period = _period(store)
    assert period["code"] == "JAN26" and period["days"] == 2 and period["gap_days"] == 2
    with pytest.raises(RuleError):
        _period(store, code="jan26")
    with pytest.raises(RuleError):
        _period(store, code="JAN26B", starts="2026-01-06", ends="2026-01-07")
    other_team = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="JAN26-OUT",
        title="Outreach",
        starts_on="2026-01-05",
        ends_on="2026-01-06",
        team="outreach",
    )
    assert other_team["team"] == "outreach"


def test_shift_rules_overlap_rest_and_bounds(clinic, uk_limits):
    store = clinic["store"]
    period = _period(store, ends="2026-01-07")
    attorney = clinic["attorney"]["id"]
    shift = _shift(store, period["id"], attorney)
    assert shift["duration_minutes"] == 480
    with pytest.raises(RuleError):  # overlap
        _shift(store, period["id"], attorney, start=600, end=700)
    with pytest.raises(RuleError):  # under 11h rest next morning
        _shift(store, period["id"], attorney, day="2026-01-06", start=180, end=500)
    ok = _shift(store, period["id"], attorney, day="2026-01-06", start=540, end=1020)
    assert ok["shift_date"] == "2026-01-06"
    with pytest.raises(ValidationError):  # outside period
        _shift(store, period["id"], attorney, day="2026-01-20")
    with pytest.raises(ValidationError):  # too long
        _shift(store, period["id"], clinic["supervisor"]["id"], start=0, end=1200)
    with pytest.raises(ValidationError):
        _shift(store, period["id"], attorney, day="2026-01-07", start=600, end=600)


def test_publish_requires_full_cover(clinic):
    store = clinic["store"]
    period = _period(store)
    with pytest.raises(RuleError):
        rota.transition_period(store, ACTOR, period["id"], to_status="published")
    _shift(store, period["id"], clinic["attorney"]["id"], "2026-01-05")
    with pytest.raises(RuleError):
        rota.transition_period(store, ACTOR, period["id"], to_status="published")
    _shift(store, period["id"], clinic["supervisor"]["id"], "2026-01-06")
    published = rota.transition_period(
        store, ACTOR, period["id"], to_status="published", on="2026-01-02"
    )
    assert published["status"] == "published" and published["gap_days"] == 0
    with pytest.raises(StateError):
        rota.transition_period(store, ACTOR, period["id"], to_status="draft")


def test_swap_flow_and_decision_guards(clinic):
    store = clinic["store"]
    period = _published(clinic)
    paralegal = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    shift_id = rota.list_shifts(store, period_id=period["id"])[0]["id"]
    with pytest.raises(ValidationError):
        rota.request_swap(store, ACTOR, shift_id=shift_id, to_staff_id=clinic["attorney"]["id"])
    swap = rota.request_swap(
        store, ACTOR, shift_id=shift_id, to_staff_id=paralegal["id"], reason="court clash"
    )
    with pytest.raises(RuleError):  # second pending swap
        rota.request_swap(store, ACTOR, shift_id=shift_id, to_staff_id=clinic["supervisor"]["id"])
    with pytest.raises(RuleError):  # attorney is a party and not an approver role
        rota.decide_swap(
            store,
            ACTOR,
            swap["id"],
            decision="approved",
            decided_by_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(RuleError):  # paralegal is a party
        rota.decide_swap(
            store, ACTOR, swap["id"], decision="approved", decided_by_staff_id=paralegal["id"]
        )
    decided = rota.decide_swap(
        store,
        ACTOR,
        swap["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-03",
    )
    assert decided["status"] == "approved"
    assert decided["shift"]["staff_id"] == paralegal["id"]
    with pytest.raises(StateError):
        rota.decide_swap(
            store,
            ACTOR,
            swap["id"],
            decision="rejected",
            decided_by_staff_id=clinic["supervisor"]["id"],
        )


def test_swap_rejected_keeps_holder_and_cancel(clinic):
    store = clinic["store"]
    period = _published(clinic)
    shifts = rota.list_shifts(store, period_id=period["id"])
    swap = rota.request_swap(
        store, ACTOR, shift_id=shifts[1]["id"], to_staff_id=clinic["supervisor"]["id"]
    )
    coordinator = intakes.add_staff(
        store, ACTOR, name="Cora Day", role="coordinator", languages="en", capacity=20
    )
    decided = rota.decide_swap(
        store,
        ACTOR,
        swap["id"],
        decision="rejected",
        decided_by_staff_id=coordinator["id"],
        note="cover too thin",
    )
    assert decided["shift"]["staff_id"] == clinic["attorney"]["id"]
    swap2 = rota.request_swap(
        store, ACTOR, shift_id=shifts[1]["id"], to_staff_id=clinic["supervisor"]["id"]
    )
    assert rota.cancel_swap(store, ACTOR, swap2["id"])["status"] == "cancelled"


def test_cancel_published_shift_needs_reason_and_close(clinic, desk_on):
    desk_on("2026-01-05")
    store = clinic["store"]
    period = _published(clinic)
    shift_id = rota.list_shifts(store, period_id=period["id"])[0]["id"]
    with pytest.raises(ValidationError):
        rota.cancel_shift(store, ACTOR, shift_id)
    cancelled = rota.cancel_shift(store, ACTOR, shift_id, reason="clinic closed")
    assert cancelled["status"] == "cancelled"
    report = rota.rota_report(store, as_of="2026-01-05")
    assert report["totals"]["gap_days"] == 1
    assert report["current_minutes_by_staff"] == {"Ana Ruiz": 480}
    desk_on("2026-01-07")
    closed = rota.transition_period(store, ACTOR, period["id"], to_status="closed", on="2026-01-07")
    assert rota.rota_report(store, as_of="2026-01-05") == report
    assert closed["status"] == "closed"
    assert all(s["status"] in ("cancelled", "completed") for s in closed["shifts"])


def test_cancel_period_cancels_shifts(clinic):
    store = clinic["store"]
    period = _period(store)
    _shift(store, period["id"], clinic["attorney"]["id"])
    with pytest.raises(ValidationError):
        rota.transition_period(store, ACTOR, period["id"], to_status="cancelled")
    cancelled = rota.transition_period(
        store, ACTOR, period["id"], to_status="cancelled", note="service paused"
    )
    assert cancelled["shifts"][0]["status"] == "cancelled"
    # The team slot is free again after cancellation.
    assert _period(store, code="JAN26C")["status"] == "draft"


def test_rota_report_stale_draft_and_lists(clinic):
    store = clinic["store"]
    _period(store)
    report = rota.rota_report(store, as_of="2026-01-10")
    assert report["totals"]["stale_drafts"] == 1
    assert rota.list_periods(store, status="draft")[0]["code"] == "JAN26"
    with pytest.raises(ValidationError):
        rota.list_periods(store, status="bogus")
