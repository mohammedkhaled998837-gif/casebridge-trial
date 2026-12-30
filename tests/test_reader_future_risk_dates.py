"""Future-dated risk steps must not clear today's register.

Hand calculation: likelihood 4 x impact 5 = inherent 20 (extreme).
One mitigation action due 3 days ago is the single overdue action,
and the risk is the single open risk. Completing that action or
closing the risk 17 days ahead would empty both lists today for
steps that have not happened, and would then refuse today's real
completion/closure as already done/closed. Both future steps are
refused by field name with nothing recorded; the same steps today
record once. The review date and action due date stay plans and
may sit in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import risks
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_risk_completion_and_closure_refused_by_name(store):
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    risk = risks.add_risk(
        store,
        ACTOR,
        title="Lease loss",
        likelihood=4,
        impact=5,
        category="premises",
        review_on=(today + timedelta(days=30)).isoformat(),
    )
    assert risk["inherent_score"] == 20 and risk["inherent_band"] == "extreme"
    action = risks.add_action(
        store,
        ACTOR,
        risk_id=risk["id"],
        title="Renew lease",
        due_on=(today - timedelta(days=3)).isoformat(),
    )
    report = risks.risk_report(store)
    assert len(report["overdue_actions"]) == 1
    assert len(report["open_risks"]) == 1

    with pytest.raises(ValidationError, match=f"on cannot be in the future: {future}"):
        risks.complete_action(store, ACTOR, action["id"], on=future)
    with pytest.raises(ValidationError, match=f"on cannot be in the future: {future}"):
        risks.close_risk(store, ACTOR, risk["id"], note="done", on=future)

    report = risks.risk_report(store)
    assert len(report["overdue_actions"]) == 1
    assert len(report["open_risks"]) == 1
    assert report["band_counts"] == {"extreme": 1}

    completed = risks.complete_action(store, ACTOR, action["id"], on=today.isoformat())
    assert completed["status"] == "done"
    assert completed["completed_on"] == today.isoformat()
    closed = risks.close_risk(
        store, ACTOR, risk["id"], note="controls in place", on=today.isoformat()
    )
    assert closed["status"] == "closed"
    assert closed["closed_on"] == today.isoformat()
    report = risks.risk_report(store)
    assert report["overdue_actions"] == []
    assert report["open_risks"] == []
