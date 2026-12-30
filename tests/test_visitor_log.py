"""Visitor log: badge uniqueness, rollcall, overstay, privacy."""

import pytest

from casebridge import visitor_log
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _visit(clinic, **overrides):
    kwargs = {
        "host_staff_id": clinic["attorney"]["id"],
        "visitor_name": "Jo Visitor",
        "badge_code": "B1",
        "signed_in_at": "2026-12-26T09:00:00+00:00",
        "expected_out_at": "2026-12-26T10:00:00+00:00",
    }
    kwargs.update(overrides)
    return visitor_log.sign_in(clinic["store"], ACTOR, **kwargs)


def test_sign_in_out_and_duration(clinic):
    store = clinic["store"]
    visit = _visit(clinic)
    assert visit["status"] == "on_site"
    out = visitor_log.sign_out(store, ACTOR, visit["id"], at="2026-12-26T09:45:00+00:00")
    assert out["status"] == "signed_out"
    assert out["minutes_on_site"] == 45
    with pytest.raises(StateError):
        visitor_log.sign_out(store, ACTOR, visit["id"], at="2026-12-26T10:00:00+00:00")


def test_badge_held_by_one_visitor_only(clinic):
    store = clinic["store"]
    visit = _visit(clinic)
    with pytest.raises(RuleError):
        _visit(clinic, visitor_name="Other Person")
    visitor_log.sign_out(store, ACTOR, visit["id"], at="2026-12-26T09:30:00+00:00")
    again = _visit(clinic, visitor_name="Other Person")
    assert again["badge_code"] == "B1"


def test_expected_out_must_follow_sign_in(clinic):
    with pytest.raises(ValidationError):
        _visit(clinic, expected_out_at="2026-12-26T08:00:00+00:00")
    with pytest.raises(ValidationError):
        _visit(clinic, signed_in_at="2026-12-26T09:00:00")  # no timezone


def test_overstay_rollcall_and_extend(clinic):
    store = clinic["store"]
    visit = _visit(clinic, escort_required=True)
    report = visitor_log.visitor_report(store, as_of="2026-12-26T11:00:00+00:00")
    assert report["totals"]["on_site"] == 1
    assert report["totals"]["overstayed"] == 1
    assert report["totals"]["escort_required_on_site"] == 1
    assert report["on_site"][0]["badge_code"] == "B1"
    visitor_log.extend_visit(
        store,
        ACTOR,
        visit["id"],
        expected_out_at="2026-12-26T12:00:00+00:00",
        reason="meeting ran long",
    )
    report = visitor_log.visitor_report(store, as_of="2026-12-26T11:00:00+00:00")
    assert report["totals"]["overstayed"] == 0
    with pytest.raises(ValidationError):
        visitor_log.extend_visit(
            store,
            ACTOR,
            visit["id"],
            expected_out_at="2026-12-26T11:30:00+00:00",
            reason="earlier is not an extension",
        )


def test_report_omits_names(clinic):
    _visit(clinic, organisation="Secret Org", note="private note")
    report = visitor_log.visitor_report(clinic["store"], as_of="2026-12-26T09:30:00+00:00")
    assert "Jo Visitor" not in str(report)
    assert "Secret Org" not in str(report)
    assert "private note" not in str(report)
