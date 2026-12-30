import pytest

from casebridge import risks
from casebridge.errors import StateError, ValidationError
from tests.conftest import ACTOR


def test_scores_and_bands(store):
    risk = risks.add_risk(
        store,
        ACTOR,
        title="Lease loss",
        likelihood=4,
        impact=5,
        category="premises",
        review_on="2027-01-01",
    )
    assert risk["inherent_score"] == 20 and risk["inherent_band"] == "extreme"
    assert risk["residual_score"] is None
    reassessed = risks.reassess_risk(
        store, ACTOR, risk["id"], residual_likelihood=2, residual_impact=5, status="mitigating"
    )
    assert reassessed["residual_score"] == 10 and reassessed["residual_band"] == "high"
    with pytest.raises(ValidationError):
        risks.add_risk(store, ACTOR, title="x", likelihood=6, impact=1)


def test_close_blocked_by_open_actions(store):
    risk = risks.add_risk(
        store, ACTOR, title="Data breach", likelihood=2, impact=5, category="digital"
    )
    action = risks.add_action(
        store, ACTOR, risk_id=risk["id"], title="Encrypt laptops", due_on="2026-12-01"
    )
    assert risks.list_risks(store)[0]["status"] == "mitigating"
    with pytest.raises(StateError):
        risks.close_risk(store, ACTOR, risk["id"], note="done")
    risks.complete_action(store, ACTOR, action["id"], on="2026-11-20")
    with pytest.raises(StateError):
        risks.complete_action(store, ACTOR, action["id"])
    closed = risks.close_risk(store, ACTOR, risk["id"], note="controls in place")
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        risks.add_action(store, ACTOR, risk_id=risk["id"], title="late")


def test_risk_report_overdue(store):
    risks.add_risk(
        store,
        ACTOR,
        title="Funding cut",
        likelihood=3,
        impact=4,
        category="financial",
        review_on="2026-11-01",
    )
    risk = risks.add_risk(
        store,
        ACTOR,
        title="Volunteer shortage",
        likelihood=3,
        impact=3,
        category="people",
        review_on="2027-06-01",
    )
    risks.add_action(store, ACTOR, risk_id=risk["id"], title="Recruit", due_on="2026-11-15")
    report = risks.risk_report(store, as_of="2026-12-01")
    assert len(report["open_risks"]) == 2
    assert len(report["overdue_reviews"]) == 1
    assert len(report["overdue_actions"]) == 1
    assert report["band_counts"] == {"high": 1, "medium": 1}
