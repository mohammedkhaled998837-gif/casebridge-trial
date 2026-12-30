"""Equality monitoring: consent, suppression, benchmarks, actions."""

import pytest

from casebridge import equality
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_person


def _profile(clinic, name, **kwargs):
    person = make_person(clinic["store"], name=name)
    return equality.set_profile(
        clinic["store"], ACTOR, person_id=person["id"], consent_on="2026-01-10", **kwargs
    )


def test_characteristics_require_live_consent(clinic):
    store = clinic["store"]
    person = make_person(store)
    with pytest.raises(RuleError, match="live consent"):
        equality.set_profile(
            store, ACTOR, person_id=person["id"], consent_status="declined", gender="female"
        )
    declined = equality.set_profile(store, ACTOR, person_id=person["id"], consent_status="declined")
    assert declined["gender"] == "unknown"
    with pytest.raises(ValidationError):
        equality.set_profile(store, ACTOR, person_id=person["id"], gender="not-a-category")


def test_withdrawal_erases_characteristics(clinic):
    store = clinic["store"]
    profile = _profile(clinic, "Jo", gender="female", ethnicity="arab", disability="disabled")
    assert profile["consent_status"] == "consented"
    withdrawn = equality.withdraw_profile(store, ACTOR, profile["id"], on="2026-02-01")
    assert withdrawn["consent_status"] == "withdrawn"
    assert withdrawn["gender"] == withdrawn["ethnicity"] == withdrawn["disability"] == "unknown"
    with pytest.raises(StateError):
        equality.withdraw_profile(store, ACTOR, profile["id"])
    # Bulk listing is metadata only.
    listed = equality.list_profiles(store)
    assert "gender" not in listed[0]
    # Single view is audit-logged.
    equality.show_profile(store, ACTOR, profile["id"])
    actions = [
        r[0]
        for r in store.conn.execute(
            "SELECT action FROM audit_log WHERE entity = 'equality_profiles'"
        ).fetchall()
    ]
    assert "equality.profile_viewed" in actions


def test_report_suppresses_small_cells_and_compares_benchmarks(clinic):
    store = clinic["store"]
    for i in range(6):
        _profile(clinic, f"Woman {i}", gender="female", disability="not_disabled")
    for i in range(2):
        _profile(clinic, f"Man {i}", gender="male", disability="disabled")
    _profile(clinic, "Declined", consent_status="declined")
    make_person(store, name="Not asked")
    equality.set_benchmark(
        store, ACTOR, dimension="gender", category="male", population_share_bp=4900, source="census"
    )
    equality.set_benchmark(
        store, ACTOR, dimension="gender", category="female", population_share_bp=5100
    )
    report = equality.equality_report(store, small_cell_threshold=3)
    assert report["persons"] == 10
    assert report["consent"]["consented"] == 8
    assert report["consent_rate_bp"] == 8000
    gender = {c["category"]: c for c in report["dimensions"]["gender"]["categories"]}
    assert gender["female"]["count"] == 6
    assert gender["female"]["share_bp"] == 7500
    # Two men is below the threshold of 3: suppressed, no count/share.
    assert gender["male"]["suppressed"] is True
    assert gender["male"]["count"] is None
    assert gender["male"]["share_bp"] is None
    disability = {c["category"]: c for c in report["dimensions"]["disability"]["categories"]}
    assert disability["disabled"]["suppressed"] is True
    # With threshold 2 the male share appears and flags under-representation.
    report2 = equality.equality_report(store, small_cell_threshold=2)
    assert {"dimension": "gender", "category": "male", "representation_ratio": 0.51} in (
        report2["under_represented"]
    )


def test_benchmark_validation_and_upsert(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        equality.set_benchmark(
            store, ACTOR, dimension="gender", category="unknown", population_share_bp=100
        )
    first = equality.set_benchmark(
        store, ACTOR, dimension="age_band", category="65_plus", population_share_bp=1800
    )
    again = equality.set_benchmark(
        store, ACTOR, dimension="age_band", category="65_plus", population_share_bp=1900
    )
    assert first["id"] == again["id"]
    assert again["population_share_bp"] == 1900
    assert len(equality.list_benchmarks(store, dimension="age_band")) == 1


def test_equality_actions_lifecycle(clinic):
    store = clinic["store"]
    action = equality.create_action(
        store,
        ACTOR,
        dimension="ethnicity",
        category="arab",
        title="Arabic outreach materials",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-01-01",
    )
    listed = equality.list_actions(store, as_of="2026-02-01")
    assert listed[0]["overdue"] is True
    with pytest.raises(RuleError, match="evidence"):
        equality.transition_action(store, ACTOR, action["id"], to_status="done")
    done = equality.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="leaflets published"
    )
    assert done["completed_on"] is not None
    with pytest.raises(StateError):
        equality.transition_action(store, ACTOR, action["id"], to_status="open")
    other = equality.create_action(store, ACTOR, dimension="gender", title="Review intake form")
    with pytest.raises(RuleError, match="reason"):
        equality.transition_action(store, ACTOR, other["id"], to_status="dropped")
    report = equality.equality_report(store, small_cell_threshold=5)
    assert report["open_actions"] == 1
