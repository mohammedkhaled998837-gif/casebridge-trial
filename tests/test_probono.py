"""Pro bono panel: matching, exclusions, capacity, placement lifecycle."""

import pytest

from casebridge import probono
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _member(store, name="Priya Shah", **kw):
    kw.setdefault("issue_areas", "housing,family")
    kw.setdefault("languages", "en,es")
    return probono.add_member(store, ACTOR, full_name=name, **kw)


def test_member_validation_and_duplicate(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        _member(store, issue_areas="tax")
    with pytest.raises(ValidationError):
        _member(store, issue_areas="")
    with pytest.raises(ValidationError):
        _member(store, capacity=0)
    member = _member(store, firm="Shah LLP")
    assert member["issue_areas"] == "housing,family"
    assert member["remaining_capacity"] == 2
    with pytest.raises(RuleError):
        _member(store, name="priya  shah", firm="Shah LLP")
    assert probono.list_members(store, status="active")[0]["id"] == member["id"]
    with pytest.raises(ValidationError):
        probono.list_members(store, status="retired")


def test_matching_scores_blockers_and_exclusions(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic, adverse=["Harbor Properties"])
    good = _member(store, name="Good Match", capacity=3)
    _member(store, name="Wrong Area", issue_areas="immigration")
    _member(store, name="Excluded", exclusions="harbor properties; Someone Else")
    paused = _member(store, name="Paused One")
    probono.transition_member(store, ACTOR, paused["id"], to_status="paused")
    result = probono.match_candidates(store, matter_id=matter["id"])
    assert result["eligible_count"] == 1
    top = result["candidates"][0]
    assert top["member_id"] == good["id"] and top["score"] == 85 and top["eligible"]
    by_name = {c["full_name"]: c for c in result["candidates"]}
    assert "does not cover housing" in by_name["Wrong Area"]["blockers"]
    assert any("exclusion" in b for b in by_name["Excluded"]["blockers"])
    assert "member is paused" in by_name["Paused One"]["blockers"]


def test_offer_accept_complete_and_capacity(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    _, _, matter2 = make_matter(clinic, name="Jo Kim")
    member = _member(store, capacity=1)
    placement = probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on="2026-02-01"
    )
    with pytest.raises(RuleError):  # duplicate open placement
        probono.offer_placement(store, ACTOR, member_id=member["id"], matter_id=matter["id"])
    with pytest.raises(RuleError):  # at capacity (offered counts)
        probono.offer_placement(store, ACTOR, member_id=member["id"], matter_id=matter2["id"])
    accepted = probono.resolve_placement(
        store, ACTOR, placement["id"], to_status="accepted", on="2026-02-03"
    )
    assert accepted["responded_on"] == "2026-02-03"
    with pytest.raises(StateError):
        probono.resolve_placement(
            store, ACTOR, placement["id"], to_status="declined", decline_reason="x"
        )
    done = probono.resolve_placement(
        store, ACTOR, placement["id"], to_status="completed", on="2026-03-01", hours_minutes=450
    )
    assert done["completed_on"] == "2026-03-01" and done["hours_minutes"] == 450
    detail = probono.list_members(store)[0]
    assert detail["completed_hours_minutes"] == 450
    assert detail["acceptance_rate_pct"] == 100.0
    assert detail["remaining_capacity"] == 1


def test_decline_requires_reason_and_second_accept_blocked(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    first = _member(store, name="First")
    second = _member(store, name="Second")
    p1 = probono.offer_placement(store, ACTOR, member_id=first["id"], matter_id=matter["id"])
    p2 = probono.offer_placement(store, ACTOR, member_id=second["id"], matter_id=matter["id"])
    with pytest.raises(ValidationError):
        probono.resolve_placement(store, ACTOR, p1["id"], to_status="declined")
    probono.resolve_placement(store, ACTOR, p1["id"], to_status="accepted")
    with pytest.raises(RuleError):
        probono.resolve_placement(store, ACTOR, p2["id"], to_status="accepted")
    declined = probono.resolve_placement(
        store, ACTOR, p2["id"], to_status="declined", decline_reason="conflict emerged"
    )
    assert declined["decline_reason"] == "conflict emerged"
    assert len(probono.list_placements(store, matter_id=matter["id"])) == 2
    assert len(probono.list_placements(store, status="accepted")) == 1


def test_member_left_blocked_with_open_placement_and_report(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    member = _member(store, capacity=2)
    placement = probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on="2026-01-10"
    )
    with pytest.raises(RuleError):
        probono.transition_member(store, ACTOR, member["id"], to_status="left")
    report = probono.probono_report(store, as_of="2026-02-01", stale_offer_days=10)
    assert report["totals"]["stale_offers"] == 1
    assert report["totals"]["active_members"] == 1
    assert "immigration" in report["uncovered_issue_areas"]
    assert "housing" not in report["uncovered_issue_areas"]
    probono.resolve_placement(store, ACTOR, placement["id"], to_status="withdrawn")
    left = probono.transition_member(store, ACTOR, member["id"], to_status="left", on="2026-02-02")
    assert left["left_on"] == "2026-02-02"
    with pytest.raises(StateError):
        probono.transition_member(store, ACTOR, member["id"], to_status="left")
    back = probono.transition_member(store, ACTOR, member["id"], to_status="active")
    assert back["left_on"] is None


def test_stale_offer_target_is_clinic_choice_never_invented(clinic):
    # Offer 2026-01-10, report 2026-02-01: 22 days old by hand.
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    member = _member(store, capacity=2)
    probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on="2026-01-10"
    )
    assert not hasattr(probono, "STALE_OFFER_DAYS")
    with pytest.raises(TypeError):
        probono.probono_report(store, as_of="2026-02-01")
    report = probono.probono_report(store, as_of="2026-02-01", stale_offer_days=10)
    assert report["stale_offer_days"] == 10
    assert report["totals"]["stale_offers"] == 1
    for target in (22, 30, None):
        report = probono.probono_report(store, as_of="2026-02-01", stale_offer_days=target)
        assert report["stale_offer_days"] == target
        assert report["totals"]["stale_offers"] == 0
    for bad in (-1, True, "soon"):
        with pytest.raises(ValidationError):
            probono.probono_report(store, as_of="2026-02-01", stale_offer_days=bad)
