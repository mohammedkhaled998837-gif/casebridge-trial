"""Reader: thanking a donation already happened, so it cannot be future-dated.

Hand check: a 2500-cent gift received 10 days ago from a named
donor is the one unthanked gift in today's report. Thanking it
17 days from today must be refused by field name and record
nothing, so it stays unthanked and today's real thank still
records once, taking unthanked from 1 to 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import donations
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_donation_thank_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    received = (today - timedelta(days=10)).isoformat()
    donor = donations.add_donor(store, ACTOR, name="Pat Donor")
    gift = donations.record_donation(
        store, ACTOR, amount_cents=2_500, received_on=received, donor_id=donor["id"]
    )
    report = donations.donations_report(store, thank_target_days=7)
    assert report["totals"]["unthanked"] == 1
    assert report["totals"]["received_cents"] == 2_500

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        donations.thank_donation(store, ACTOR, gift["id"], on=future)

    report = donations.donations_report(store, thank_target_days=7)
    assert report["totals"]["unthanked"] == 1
    assert donations.list_donations(store)[0]["thanked_on"] is None

    thanked = donations.thank_donation(store, ACTOR, gift["id"], on=today.isoformat())
    assert thanked["thanked_on"] == today.isoformat()
    report = donations.donations_report(store, thank_target_days=7)
    assert report["totals"]["unthanked"] == 0
    assert report["totals"]["received_cents"] == 2_500
