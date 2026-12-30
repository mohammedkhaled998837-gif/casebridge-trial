"""Future-dated referral follow-up completion must be refused by name.

Hand calculation: a referral sent 20 days ago with a follow-up due
3 days ago is the partner's one pending and one overdue follow-up
today. Completing it 17 days from now (chaining a next follow-up
24 days from now) must record nothing: still 1 pending, 1 overdue,
and no chained follow-up. Completing it today, chaining a next
follow-up 7 days from now (a plan), records once: the overdue
count clears to 0 and the one pending follow-up is the chained
one due in 7 days.
"""

from datetime import date, timedelta

import pytest
from conftest import ACTOR, make_matter

from casebridge import partners, scheduling
from casebridge.errors import ValidationError


def _day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


def test_future_followup_completion_refused_by_name(clinic):
    store = clinic["store"]
    partner = partners.add_partner(
        store, ACTOR, organisation="Housing Alliance", issue_areas="housing", response_target_days=7
    )
    _person, _intake, matter = make_matter(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="Specialist help",
        sent_on=_day(-20),
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    followup = partners.add_followup(store, ACTOR, referral["id"], due_on=_day(-3))
    report = partners.partner_report(store)[0]
    assert report["pending_followups"] == 1
    assert report["overdue_followups"] == 1

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        partners.complete_followup(
            store,
            ACTOR,
            followup["id"],
            completed_on=_day(17),
            outcome="Partner replied",
            next_due_on=_day(24),
        )
    report = partners.partner_report(store)[0]
    assert report["pending_followups"] == 1
    assert report["overdue_followups"] == 1
    listed = partners.list_followups(store, status="pending")
    assert [row["id"] for row in listed] == [followup["id"]]

    done = partners.complete_followup(
        store,
        ACTOR,
        followup["id"],
        completed_on=_day(0),
        outcome="Partner replied",
        next_due_on=_day(7),
    )
    assert done["status"] == "done"
    assert done["completed_on"] == _day(0)
    assert done["next_followup"]["due_on"] == _day(7)
    report = partners.partner_report(store)[0]
    assert report["pending_followups"] == 1
    assert report["overdue_followups"] == 0
