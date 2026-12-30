"""Future-dated asset movements are refused by name (money-seven case 3).

Hand calculation: a laptop bought today for 1200.00 is 120000 cents
in stock. Acquiring, assigning, returning, repairing, servicing or
stocktaking it 17 days from now has not happened, so each attempt is
refused naming its field and the register still shows one in-stock
asset at 120000 cents with only its registration event. Planned
dates (warranty, next service due, audit due) stay legal.
"""

from datetime import date, timedelta

import pytest

from casebridge import assets
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_asset_movements_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="acquired_on cannot be in the future"):
        assets.add_asset(
            store,
            ACTOR,
            tag="LT-FUT",
            name="Future laptop",
            acquired_on=future,
            purchase_cents=120_000,
        )
    assert assets.list_assets(store) == []

    asset = assets.add_asset(
        store,
        ACTOR,
        tag="LT-001",
        name="Intake laptop",
        acquired_on=date.today().isoformat(),
        purchase_cents=120_000,
        warranty_until=(date.today() + timedelta(days=365)).isoformat(),
    )
    assert asset["status"] == "in_stock" and asset["purchase_cents"] == 120_000

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        assets.assign_asset(store, ACTOR, asset["id"], staff_id=clinic["attorney"]["id"], on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        assets.transition_asset(
            store, ACTOR, asset["id"], to_status="in_repair", on=future, note="Battery"
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        assets.record_service(store, ACTOR, asset["id"], on=future)
    with pytest.raises(ValidationError, match="started_on cannot be in the future"):
        assets.create_audit(
            store,
            ACTOR,
            title="Year-end stocktake",
            lead_staff_id=clinic["supervisor"]["id"],
            started_on=future,
            due_on=(date.today() + timedelta(days=30)).isoformat(),
        )

    listed = assets.list_assets(store)
    assert len(listed) == 1
    assert listed[0]["status"] == "in_stock"
    assert listed[0]["purchase_cents"] == 120_000
    assert listed[0]["last_service_on"] is None

    assigned = assets.assign_asset(
        store, ACTOR, asset["id"], staff_id=clinic["attorney"]["id"], on=date.today().isoformat()
    )
    assert assigned["status"] == "assigned"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        assets.return_asset(store, ACTOR, asset["id"], on=future)
    returned = assets.return_asset(store, ACTOR, asset["id"], on=date.today().isoformat())
    assert returned["status"] == "in_stock"
