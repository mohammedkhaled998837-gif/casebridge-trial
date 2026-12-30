"""Reader: a panel expense that already happened cannot be dated tomorrow.

Hand numbers: one travel claim of 18.75 (1875 cents, under the
clinic's 2500-cent receipt threshold) claimed ten days ago, approved
nine days ago and paid today leaves exactly one expense, status
paid, amount_cents 1875. The same claim dated in the future, and an
approval or payment dated in the future, must be refused by field
name and record nothing (money-seven case 3).
"""

from datetime import date, timedelta

import pytest

from casebridge import involvement, involvement_actions
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES


def test_future_panel_expense_claim_and_payment_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    panel = involvement.create_panel(
        store,
        ACTOR,
        name="Voices",
        facilitator_staff_id=clinic["supervisor"]["id"],
        starts_on=(today - timedelta(days=30)).isoformat(),
    )
    member = involvement.add_member(
        store, ACTOR, panel_id=panel["id"], display_name="Jo", consent_to_contact=True
    )
    member = involvement.transition_member(
        store, ACTOR, member["id"], to_status="active", on=(today - timedelta(days=29)).isoformat()
    )
    with pytest.raises(ValidationError, match="claimed_on cannot be in the future"):
        involvement_actions.claim_expense(
            store,
            ACTOR,
            member_id=member["id"],
            amount_cents=1875,
            kind="travel",
            claimed_on=future,
            choices=CHOICES,
        )
    assert involvement_actions.list_expenses(store, member_id=member["id"]) == []
    claim = involvement_actions.claim_expense(
        store,
        ACTOR,
        member_id=member["id"],
        amount_cents=1875,
        kind="travel",
        claimed_on=(today - timedelta(days=10)).isoformat(),
        choices=CHOICES,
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        involvement_actions.transition_expense(
            store, ACTOR, claim["id"], to_status="approved", on=future
        )
    approved = involvement_actions.transition_expense(
        store, ACTOR, claim["id"], to_status="approved", on=(today - timedelta(days=9)).isoformat()
    )
    assert approved["status"] == "approved" and approved["paid_on"] is None
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        involvement_actions.transition_expense(
            store, ACTOR, claim["id"], to_status="paid", on=future
        )
    paid = involvement_actions.transition_expense(
        store, ACTOR, claim["id"], to_status="paid", on=today.isoformat()
    )
    assert paid["status"] == "paid" and paid["paid_on"] == today.isoformat()
    rows = involvement_actions.list_expenses(store, member_id=member["id"])
    assert [(row["amount_cents"], row["status"]) for row in rows] == [(1875, "paid")]
