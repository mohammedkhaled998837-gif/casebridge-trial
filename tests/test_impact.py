import pytest

from casebridge import impact
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_outcome_hierarchy_requires_longer_parent(store):
    long_term = impact.add_outcome(store, ACTOR, title="Stable housing", level="long")
    medium = impact.add_outcome(
        store, ACTOR, title="Tenancies sustained", level="medium", parent_id=long_term["id"]
    )
    short = impact.add_outcome(
        store, ACTOR, title="Advice understood", level="short", parent_id=medium["id"]
    )
    assert [o["id"] for o in impact.list_outcomes(store)] == [
        short["id"],
        medium["id"],
        long_term["id"],
    ]
    with pytest.raises(RuleError):
        impact.add_outcome(store, ACTOR, title="Bad", level="long", parent_id=short["id"])
    with pytest.raises(RuleError):
        impact.add_outcome(store, ACTOR, title="Same", level="short", parent_id=short["id"])


def test_indicator_measurement_attainment_and_overlap(store):
    outcome = impact.add_outcome(store, ACTOR, title="Confidence", level="short")
    indicator = impact.add_indicator(
        store,
        ACTOR,
        outcome_id=outcome["id"],
        name="Clients reporting confidence",
        target_value=80,
        baseline_value=40,
        method="exit survey",
    )
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start="2026-01-01",
        period_end="2026-03-31",
        value=70,
        sample_size=120,
    )
    listed = impact.list_indicators(store, outcome_id=outcome["id"])[0]
    assert listed["progress_pct"] == 75.0
    assert listed["rag"] == "amber"
    assert listed["latest_sample_size"] == 120
    with pytest.raises(RuleError):
        impact.record_measurement(
            store,
            ACTOR,
            indicator_id=indicator["id"],
            period_start="2026-03-01",
            period_end="2026-06-30",
            value=72,
        )
    with pytest.raises(ValidationError):
        impact.add_indicator(
            store, ACTOR, outcome_id=outcome["id"], name="Flat", target_value=5, baseline_value=5
        )


def test_lower_direction_and_retire(store):
    outcome = impact.add_outcome(store, ACTOR, title="Waiting time", level="medium")
    indicator = impact.add_indicator(
        store,
        ACTOR,
        outcome_id=outcome["id"],
        name="Median wait days",
        target_value=10,
        baseline_value=30,
        direction="lower",
        unit="days",
    )
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start="2026-01-01",
        period_end="2026-01-31",
        value=12,
    )
    assert impact.list_indicators(store)[0]["progress_pct"] == 90.0
    impact.retire_indicator(store, ACTOR, indicator["id"])
    with pytest.raises(StateError):
        impact.record_measurement(
            store,
            ACTOR,
            indicator_id=indicator["id"],
            period_start="2026-02-01",
            period_end="2026-02-28",
            value=11,
        )


def test_achieved_needs_measurement_and_report_claims(store):
    outcome = impact.add_outcome(store, ACTOR, title="Access", level="short")
    with pytest.raises(RuleError):
        impact.transition_outcome(store, ACTOR, outcome["id"], "achieved")
    indicator = impact.add_indicator(
        store, ACTOR, outcome_id=outcome["id"], name="Reached", target_value=100
    )
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start="2026-01-01",
        period_end="2026-03-31",
        value=95,
    )
    report = impact.impact_report(store)
    assert report["outcomes"][0]["claim_supported"] is False
    assert report["totals"]["unsupported_claims"] == 1
    impact.add_evidence(
        store,
        ACTOR,
        outcome_id=outcome["id"],
        title="Exit survey Q1",
        strength="strong",
        period_start="2026-01-01",
        period_end="2026-03-31",
    )
    report = impact.impact_report(store)
    assert report["outcomes"][0]["claim_supported"] is True
    assert report["outcomes"][0]["evidence_by_strength"] == {"strong": 1}
    assert impact.transition_outcome(store, ACTOR, outcome["id"], "achieved")["status"] == (
        "achieved"
    )


def test_indicator_change_since_first(store):
    outcome = impact.add_outcome(store, ACTOR, title="Access", level="short")
    indicator = impact.add_indicator(
        store, ACTOR, outcome_id=outcome["id"], name="Reached", target_value=100
    )
    for start, end, value in (("2026-01-01", "2026-03-31", 50), ("2026-04-01", "2026-06-30", 65)):
        impact.record_measurement(
            store,
            ACTOR,
            indicator_id=indicator["id"],
            period_start=start,
            period_end=end,
            value=value,
        )
    listed = impact.list_indicators(store)[0]
    assert listed["measurement_count"] == 2
    assert listed["change_since_first"] == 15
