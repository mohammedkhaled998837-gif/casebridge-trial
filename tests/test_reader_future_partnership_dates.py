"""Future-dated partnership MOU steps are refused by field name.

Hand calculation: one MOU that started 30 days ago with one active
protocol and one commitment due 3 days ago, so today's report shows
exactly 1 overdue commitment and 0 active MOUs. Signing, activating,
completing the commitment, or terminating dated 17 days ahead must
not sign, activate, clear the overdue commitment, or terminate
today; nothing is recorded on a refused date. The MOU period, the
commitment due date, and the protocol review date stay plans. The
same steps dated today record once: signed and active today, the
commitment done today, and the overdue total back to 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import partners, partnerships
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_partnership_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    partner = partners.add_partner(
        store,
        ACTOR,
        organisation="Housing Advice Alliance",
        issue_areas="housing",
        response_target_days=7,
    )
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="Joint housing clinic",
        starts_on=(today - timedelta(days=30)).isoformat(),
        ends_on=(today + timedelta(days=335)).isoformat(),
        review_on=(today + timedelta(days=60)).isoformat(),
    )
    partnerships.add_protocol(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Referral pathway",
        review_on=(today + timedelta(days=90)).isoformat(),
    )
    commitment = partnerships.add_commitment(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Monthly joint review",
        due_on=(today - timedelta(days=3)).isoformat(),
    )
    totals = partnerships.partnership_report(store)["totals"]
    assert totals["active"] == 0
    assert totals["overdue_commitments"] == 1

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on=future)
    refused = partnerships.list_mous(store)[0]
    assert refused["status"] == "draft"
    assert refused["signed_on"] is None

    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on=today.isoformat())
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        partnerships.transition_mou(store, ACTOR, mou["id"], "active", on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        partnerships.complete_commitment(
            store, ACTOR, commitment["id"], evidence_note="Minutes filed", on=future
        )
    refused = partnerships.list_mous(store)[0]
    assert refused["status"] == "signed"
    assert refused["signed_on"] == today.isoformat()
    open_commitment = partnerships.list_commitments(store, mou_id=mou["id"])[0]
    assert open_commitment["status"] == "open"
    assert open_commitment["completed_on"] is None
    totals = partnerships.partnership_report(store)["totals"]
    assert totals["active"] == 0
    assert totals["overdue_commitments"] == 1

    partnerships.transition_mou(store, ACTOR, mou["id"], "active", on=today.isoformat())
    done = partnerships.complete_commitment(
        store, ACTOR, commitment["id"], evidence_note="Minutes filed", on=today.isoformat()
    )
    assert done["status"] == "done"
    assert done["completed_on"] == today.isoformat()
    totals = partnerships.partnership_report(store)["totals"]
    assert totals["active"] == 1
    assert totals["overdue_commitments"] == 0

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        partnerships.transition_mou(store, ACTOR, mou["id"], "terminated", on=future)
    assert partnerships.list_mous(store)[0]["status"] == "active"
    partnerships.transition_mou(store, ACTOR, mou["id"], "terminated", on=today.isoformat())
    assert partnerships.list_mous(store)[0]["status"] == "terminated"
