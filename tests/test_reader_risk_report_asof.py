"""A risk closed in April still stood open in March's report.

Hand numbers: one risk, likelihood 3 x impact 4 = 12 (high band),
review due 2026-03-01, one mitigation action due 2026-03-15.
On 2026-03-31 the report must show 1 open risk, band high: 1,
1 overdue review and 1 overdue action -- also after the action is
completed on 2026-04-10 and the risk closed on 2026-04-12. On
2026-04-30 the risk is closed and nothing is overdue.
"""

from casebridge import risks
from tests.conftest import ACTOR


def test_risk_report_as_of_keeps_that_day_open(store):
    risk = risks.add_risk(
        store,
        ACTOR,
        title="Funding cut",
        likelihood=3,
        impact=4,
        category="financial",
        review_on="2026-03-01",
    )
    action = risks.add_action(
        store, ACTOR, risk_id=risk["id"], title="Diversify", due_on="2026-03-15"
    )
    risks.complete_action(store, ACTOR, action["id"], on="2026-04-10")
    risks.close_risk(store, ACTOR, risk["id"], note="done", on="2026-04-12")

    march = risks.risk_report(store, as_of="2026-03-31")
    assert len(march["open_risks"]) == 1
    assert march["open_risks"][0]["status"] != "closed"
    assert march["open_risks"][0]["closed_on"] is None
    assert march["band_counts"] == {"high": 1}
    assert len(march["overdue_reviews"]) == 1
    assert len(march["overdue_actions"]) == 1
    assert march["overdue_actions"][0]["status"] == "open"
    assert march["overdue_actions"][0]["completed_on"] is None

    april = risks.risk_report(store, as_of="2026-04-30")
    assert april["open_risks"] == []
    assert april["band_counts"] == {}
    assert april["overdue_reviews"] == []
    assert april["overdue_actions"] == []
