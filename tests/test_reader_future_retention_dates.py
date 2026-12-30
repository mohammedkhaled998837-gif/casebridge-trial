"""Future-dated retention movements are refused by field name.

Hand calculation: a matter closed 60 days ago under a 1-month
retention policy is due today (retain-until about 30 days ago).
Placing or releasing a legal hold, archiving, or destroying it
17 days from now records steps that have not happened; a future
destruction would even blank the matter title today. Each refusal
records nothing. The same steps today record once, and extending
retain-until into the future stays a legitimate plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import matters, retention
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def test_future_retention_movements_refused_by_name(clinic):
    store = clinic["store"]
    supervisor_id = clinic["supervisor"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on=(today - timedelta(days=60)).isoformat(),
        reason="work complete",
        force_reason="documents settled verbally",
        outcome_code="advice_only",
    )
    retention.seed_default_policies(store, ACTOR)
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter")[0]
    assert item["due"] is True
    assert item["status"] == "retained"

    with pytest.raises(ValidationError, match="placed_on cannot be in the future"):
        retention.place_hold(
            store, ACTOR, item["id"], reason="audit", placed_by=supervisor_id, placed_on=future
        )
    current = retention.get_item(store, item["id"])
    assert current["legal_hold"] is False
    assert current["hold_placed_on"] is None

    held = retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="audit",
        placed_by=supervisor_id,
        placed_on=today.isoformat(),
    )
    assert held["legal_hold"] is True

    with pytest.raises(ValidationError, match="released_on cannot be in the future"):
        retention.release_hold(store, ACTOR, item["id"], reason="done", released_on=future)
    assert retention.get_item(store, item["id"])["legal_hold"] is True

    released = retention.release_hold(
        store, ACTOR, item["id"], reason="done", released_on=today.isoformat()
    )
    assert released["legal_hold"] is False

    with pytest.raises(ValidationError, match="archived_on cannot be in the future"):
        retention.archive_item(store, ACTOR, item["id"], archived_on=future)
    current = retention.get_item(store, item["id"])
    assert current["status"] == "retained"
    assert current["archived_on"] is None

    # Extending retain-until ahead is a plan and still passes; then
    # bring the due date back by restoring the 1-month policy item
    # state through a fresh extension check only.
    extended = retention.extend_retention(
        store,
        ACTOR,
        item["id"],
        retain_until=(today + timedelta(days=30)).isoformat(),
        reason="review pending",
    )
    assert extended["retain_until"] == (today + timedelta(days=30)).isoformat()

    with pytest.raises(ValidationError, match="destroyed_on cannot be in the future"):
        retention.destroy_item(
            store,
            ACTOR,
            item["id"],
            destroyed_on=future,
            method="shredding",
            approved_by=supervisor_id,
        )
    current = retention.get_item(store, item["id"])
    assert current["status"] == "retained"
    assert current["destroyed_on"] is None
    # The future destruction did not blank the matter today.
    assert matters.get_matter(store, matter["id"])["title"] != "[destroyed]"
