"""Slice2: four invented constants are clinic choices, none assumed."""

from datetime import date

import pytest
from conftest import ACTOR, make_matter

from casebridge import dse, kitchen_fridges, waitlist, wellbeing
from casebridge.errors import ValidationError

URGENCY = {
    "urgency_low_points": 3,
    "urgency_normal_points": 7,
    "urgency_high_points": 11,
    "urgency_emergency_points": 13,
}
WEIGHTS = {
    "aging_points_per_day": 2,
    "aging_cap_days": 90,
    "eligibility_within_points": 10,
    "eligibility_borderline_points": 0,
    "eligibility_over_points": -20,
    "eligibility_unassessed_points": 0,
    **URGENCY,
}


def test_dse_review_interval_is_clinic_choice(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    with pytest.raises(TypeError):
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=attorney,
            assessed_by_staff_id=supervisor,
            assessed_on="2026-01-01",
        )
    # Hand: 2026-01-01 + 90 days = 2026-04-01 (not invented 365).
    row = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2026-01-01",
        review_interval_days=90,
    )
    assert row["review_due_on"] == "2026-04-01"
    with pytest.raises(ValidationError, match="review_interval_days"):
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=supervisor,
            assessed_by_staff_id=attorney,
            assessed_on="2026-01-01",
            review_interval_days=0,
        )


def test_waitlist_urgency_points_are_clinic_choices():
    # Hand: high 11 + aging 30*2=60 + within 10 = 81 (not invented 60).
    score = waitlist.triage_score(
        urgency="high",
        eligibility="within",
        enqueued_on=date(2026, 1, 1),
        as_of=date(2026, 1, 31),
        **WEIGHTS,
    )
    assert score["urgency_points"] == 11 and score["score"] == 81


def test_fridge_target_is_stated_not_kind_default(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="target_max_c_x10"):
        kitchen_fridges.add_fridge(store, ACTOR, code="FR-X", kind="freezer")
    fridge = kitchen_fridges.add_fridge(
        store, ACTOR, code="FR-Y", kind="freezer", target_max_c_x10=-150
    )
    assert fridge["target_max_c_x10"] == -150  # stated, not invented -180


def test_wellbeing_priority_weights_are_clinic_choices(clinic):
    make_matter(clinic, name="Weighted Person")
    store = clinic["store"]
    with pytest.raises(TypeError):
        wellbeing.caseload_load(store)
    load = {
        r["staff_id"]: r
        for r in wellbeing.caseload_load(
            store,
            priority_emergency_weight=4,
            priority_high_weight=3,
            priority_normal_weight=2,
            priority_low_weight=1,
        )
    }
    attorney = load[clinic["attorney"]["id"]]
    assert attorney["open_matters"] == 1
    assert attorney["weighted_load"] in (1, 2, 3, 4)  # stated weight, not 0.5..3.0 defaults
