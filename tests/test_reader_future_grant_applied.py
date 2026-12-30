"""Reader: a grant application already happened, so it cannot be future-dated.

Hand check: a 100000-cent grant applied for 17 days from today must
be refused by field name and record nothing, so no grant exists to
award today. The same grant applied today, with planned start in
24 days and end in 200 days, records once as applied for 100000
cents and can be awarded today; the planned dates stay future.
"""

from datetime import date, timedelta

import pytest

from casebridge import funding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_grant_application_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    planned = {
        "starts_on": (today + timedelta(days=24)).isoformat(),
        "ends_on": (today + timedelta(days=200)).isoformat(),
        "reporting_due_on": (today + timedelta(days=100)).isoformat(),
    }

    with pytest.raises(ValidationError, match="applied_on cannot be in the future"):
        funding.add_grant(
            store,
            ACTOR,
            programme_id=programme["id"],
            funder="City Foundation",
            amount_cents=100_000,
            currency="EGP",
            reference="CF-1",
            applied_on=(today + timedelta(days=17)).isoformat(),
            **planned,
        )
    assert funding.list_grants(store) == []

    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=100_000,
        currency="EGP",
        reference="CF-1",
        applied_on=today.isoformat(),
        **planned,
    )
    assert grant["status"] == "applied"
    assert grant["amount_cents"] == 100_000
    assert grant["applied_on"] == today.isoformat()
    assert grant["starts_on"] == planned["starts_on"]
    awarded = funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    assert awarded["status"] == "awarded"
    assert len(funding.list_grants(store)) == 1
