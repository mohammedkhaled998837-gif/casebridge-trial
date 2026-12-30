import pytest
from conftest import ACTOR, make_matter

from casebridge import partners, scheduling
from casebridge.errors import RuleError, StateError, ValidationError


def make_partner(store, **kwargs):
    return partners.add_partner(
        store,
        ACTOR,
        organisation="Housing Alliance",
        issue_areas="housing,benefits",
        response_target_days=7,
        **kwargs,
    )


def test_partner_roster_and_referral_link(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    assert partner["issue_area_list"] == ["benefits", "housing"]
    with pytest.raises(RuleError):
        make_partner(store)
    _p, _i, matter = make_matter(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="Specialist help",
        sent_on="2026-01-10",
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    assert referral["organisation"] == "Housing Alliance"
    assert referral["partner_id"] == partner["id"]
    assert partners.get_partner(store, partner["id"])["open_referrals"] == 1
    with pytest.raises(RuleError):  # open referral blocks deactivation
        partners.deactivate_partner(store, ACTOR, partner["id"])


def test_partner_issue_coverage_and_name_match(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    _p, _i, matter = make_matter(clinic, name="Family Client", issue="family")
    with pytest.raises(RuleError):
        scheduling.add_referral(
            store,
            ACTOR,
            organisation="",
            reason="x",
            sent_on="2026-01-10",
            matter_id=matter["id"],
            partner_id=partner["id"],
        )
    _p2, _i2, housing = make_matter(clinic, name="Housing Client")
    with pytest.raises(RuleError):
        scheduling.add_referral(
            store,
            ACTOR,
            organisation="Wrong Name",
            reason="x",
            sent_on="2026-01-10",
            matter_id=housing["id"],
            partner_id=partner["id"],
        )


def test_followup_lifecycle_and_chaining(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    _p, _i, matter = make_matter(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="x",
        sent_on="2026-01-10",
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    with pytest.raises(ValidationError):
        partners.add_followup(store, ACTOR, referral["id"], due_on="2026-01-09")
    followup = partners.add_followup(store, ACTOR, referral["id"], due_on="2026-01-17")
    listed = partners.list_followups(store, status="pending", today="2026-01-20")
    assert listed[0]["overdue"] is True
    assert listed[0]["days_until_due"] == -3
    done = partners.complete_followup(
        store,
        ACTOR,
        followup["id"],
        completed_on="2026-01-20",
        outcome="Partner confirmed receipt",
        next_due_on="2026-01-27",
    )
    assert done["status"] == "done"
    assert done["next_followup"]["due_on"] == "2026-01-27"
    with pytest.raises(StateError):
        partners.complete_followup(
            store, ACTOR, followup["id"], completed_on="2026-01-21", outcome="again"
        )


def test_partner_report_aging(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    _p, _i, matter = make_matter(clinic)
    scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="x",
        sent_on="2026-01-01",
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    report = partners.partner_report(store, today="2026-01-20")
    assert report[0]["oldest_open_days"] == 19
    assert report[0]["open_beyond_target"] == 1
    assert partners.list_partners(store, issue_area="family") == []
    assert len(partners.list_partners(store, issue_area="housing")) == 1


def test_partner_update_and_followup_snooze(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    updated = partners.update_partner(
        store,
        ACTOR,
        partner["id"],
        contact="intake@example.org",
        issue_areas="housing",
        response_target_days=10,
    )
    assert updated["contact"] == "intake@example.org"
    assert updated["issue_area_list"] == ["housing"]
    assert updated["response_target_days"] == 10
    with pytest.raises(ValidationError):
        partners.update_partner(store, ACTOR, partner["id"])
    _p, _i, matter = make_matter(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="x",
        sent_on="2026-01-10",
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    followup = partners.add_followup(store, ACTOR, referral["id"], due_on="2026-01-17")
    with pytest.raises(ValidationError):
        partners.snooze_followup(store, ACTOR, followup["id"], due_on="2026-01-17")
    snoozed = partners.snooze_followup(
        store, ACTOR, followup["id"], due_on="2026-01-24", note="partner on leave"
    )
    assert snoozed["due_on"] == "2026-01-24"
    assert "partner on leave" in snoozed["note"]
