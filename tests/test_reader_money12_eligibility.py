"""Money case 12: a word-only correction keeps the old terms.

Hand numbers: household of 1, monthly income 1,000.00, screened when
the clinic's limit was 1,000.00 and its borderline band 110%, so the
band is "within" with limit_cents=100000 recorded. The clinic then
lowers its limit to 500.00 (income would now be over: 1,000.00 is
more than 500.00 x 110% = 550.00). Correcting only the spelling of
the person's name must leave the recorded band exactly as judged on
the screening day -- difference 0 -- while the conflict check, which
the name does feed, is rechecked in place. Correcting the income
itself still invalidates the screening.
"""

from conftest import ACTOR, make_person

from casebridge import intakes, settings


def _choices(base_cents):
    return settings.UserChoiceSettings(
        eligibility_base_cents=base_cents,
        eligibility_per_person_cents=1_000,
        eligibility_borderline_percent=110,
        staff_capacity=20,
        receipt_threshold_cents=2_500,
        supervisor_threshold_cents=50_000,
        small_cell_threshold=5,
        attention_within_days=14,
    )


def test_name_correction_keeps_screening_day_eligibility(clinic):
    store = clinic["store"]
    person = make_person(store, name="Omar Haddad", household=1, income=100_000)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        received_on="2026-03-01",
        summary="rent arrears",
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=_choices(100_000)
    )
    assert screened["eligibility"] == "within"
    assert screened["eligibility_note"] == "limit_cents=100000"

    # The limit is now 500.00; only a name spelling is corrected.
    intakes.update_person(store, ACTOR, person["id"], full_name="Omar Haddadd")
    after = intakes.get_intake(store, intake["id"])
    assert after["status"] == "screening"
    assert after["eligibility"] == "within"
    assert after["eligibility_note"] == "limit_cents=100000"
    assert after["conflict_status"] == "clear"

    # Correcting an eligibility input still invalidates the screening.
    intakes.update_person(store, ACTOR, person["id"], monthly_income_cents=100_001)
    invalidated = intakes.get_intake(store, intake["id"])
    assert invalidated["status"] == "new"
    assert invalidated["eligibility"] == "unassessed"
