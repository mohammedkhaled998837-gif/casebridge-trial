"""Future-dated impact measurements and evidence are refused by name.

Hand calculation: baseline 40, target 80, past measurement 60 gives
(60 - 40) / (80 - 40) = 50.0% progress. A measurement dated ahead
with value 80 would show 100.0% today for a period that has not
happened, and future evidence would support the claim today.
"""

from datetime import date, timedelta

import pytest

from casebridge import impact
from casebridge.errors import ValidationError

ACTOR = "coordinator"


def test_future_measurement_and_evidence_refused_by_name(store):
    today = date.today()
    future = today + timedelta(days=17)
    future_end = future + timedelta(days=30)
    outcome = impact.add_outcome(store, ACTOR, title="Confidence", level="short")
    indicator = impact.add_indicator(
        store,
        ACTOR,
        outcome_id=outcome["id"],
        name="Clients reporting confidence",
        target_value=80,
        baseline_value=40,
    )
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start=(today - timedelta(days=90)).isoformat(),
        period_end=(today - timedelta(days=1)).isoformat(),
        value=60,
        sample_size=10,
    )
    listed = impact.list_indicators(store)[0]
    assert listed["progress_pct"] == 50.0
    assert listed["measurement_count"] == 1

    with pytest.raises(ValidationError, match="period_start cannot be in the future"):
        impact.record_measurement(
            store,
            ACTOR,
            indicator_id=indicator["id"],
            period_start=future.isoformat(),
            period_end=future_end.isoformat(),
            value=80,
            sample_size=99,
        )
    with pytest.raises(ValidationError, match="period_end cannot be in the future"):
        impact.record_measurement(
            store,
            ACTOR,
            indicator_id=indicator["id"],
            period_start=today.isoformat(),
            period_end=future.isoformat(),
            value=80,
        )
    with pytest.raises(ValidationError, match="period_start cannot be in the future"):
        impact.add_evidence(
            store,
            ACTOR,
            outcome_id=outcome["id"],
            title="Future survey",
            period_start=future.isoformat(),
            period_end=future_end.isoformat(),
            strength="strong",
        )
    with pytest.raises(ValidationError, match="period_end cannot be in the future"):
        impact.add_evidence(
            store,
            ACTOR,
            outcome_id=outcome["id"],
            title="Unfinished survey",
            period_start=today.isoformat(),
            period_end=future.isoformat(),
            strength="strong",
        )

    listed = impact.list_indicators(store)[0]
    assert listed["progress_pct"] == 50.0
    assert listed["measurement_count"] == 1
    assert listed["latest_period_end"] == (today - timedelta(days=1)).isoformat()
    report = impact.impact_report(store)
    assert report["outcomes"][0]["evidence_count"] == 0
    assert report["outcomes"][0]["claim_supported"] is False

    # The same steps dated today record once: value 80 is 100.0%.
    impact.record_measurement(
        store,
        ACTOR,
        indicator_id=indicator["id"],
        period_start=today.isoformat(),
        period_end=today.isoformat(),
        value=80,
        sample_size=12,
    )
    impact.add_evidence(
        store,
        ACTOR,
        outcome_id=outcome["id"],
        title="Exit survey",
        period_start=(today - timedelta(days=30)).isoformat(),
        period_end=today.isoformat(),
        strength="strong",
    )
    listed = impact.list_indicators(store)[0]
    assert listed["progress_pct"] == 100.0
    assert listed["measurement_count"] == 2
    assert impact.impact_report(store)["outcomes"][0]["claim_supported"] is True
