"""The pinned today() reaches intake refusal; the clinic day still rules.

Hand numbers: conftest pins validation.today() to 2028-01-01, so an
intake received 2027-05-20 (and corrected to 2027-05-21) records,
while 2028-01-02, the day after the pin, is still refused. Without
the pin, the clinic's own day is the limit both ways: clinic on
2026-01-06 accepts 2026-01-06 and refuses 2026-01-07, and a clinic
still on 2026-01-05 refuses 2026-01-06 even though the device day
is later.
"""

from datetime import datetime, timezone

import pytest

from casebridge import intakes, settings
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR, make_person

CAIRO = "Africa/Cairo"


def test_pinned_today_reaches_intake_add_and_update(clinic):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Walked in",
        received_on="2027-05-20",
        clinic_timezone=CAIRO,
    )
    assert intake["received_on"] == "2027-05-20"
    updated = intakes.update_intake(
        store,
        ACTOR,
        intake["id"],
        summary="Walked in",
        issue_area="housing",
        received_on="2027-05-21",
        clinic_timezone=CAIRO,
    )
    assert updated["received_on"] == "2027-05-21"
    with pytest.raises(RuleError, match="received_on 2028-01-02"):
        intakes.add_intake(
            store,
            ACTOR,
            person_id=person["id"],
            issue_area="housing",
            summary="Day after the pin",
            received_on="2028-01-02",
            clinic_timezone=CAIRO,
        )
    with pytest.raises(ValidationError, match="clinic_timezone"):
        intakes.add_intake(
            store,
            ACTOR,
            person_id=person["id"],
            issue_area="housing",
            summary="Bad zone name",
            received_on="2027-05-20",
            clinic_timezone="Not/AZone",
        )


def test_future_intake_uses_clinic_day_ahead_and_behind(clinic, monkeypatch):
    store = clinic["store"]
    person = make_person(store)
    # 2026-01-05T22:30Z is 2026-01-06 00:30 in Cairo.
    ahead = datetime(2026, 1, 5, 22, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(settings, "clinic_now", lambda zone: ahead.astimezone(zone))
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="After clinic midnight",
        received_on="2026-01-06",
        clinic_timezone=CAIRO,
    )
    assert intake["received_on"] == "2026-01-06"
    with pytest.raises(RuleError, match="in the future"):
        intakes.add_intake(
            store,
            ACTOR,
            person_id=person["id"],
            issue_area="housing",
            summary="Tomorrow at the clinic",
            received_on="2026-01-07",
            clinic_timezone=CAIRO,
        )
    # Clinic still on 2026-01-05: 2026-01-06 has not happened there,
    # whatever the device day says.
    behind = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(settings, "clinic_now", lambda zone: behind.astimezone(zone))
    with pytest.raises(RuleError, match="in the future"):
        intakes.update_intake(
            store,
            ACTOR,
            intake["id"],
            summary="After clinic midnight",
            issue_area="housing",
            received_on="2026-01-06",
            clinic_timezone=CAIRO,
        )
