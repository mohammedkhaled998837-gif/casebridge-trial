"""A confidential-waste collection that already happened cannot be
dated tomorrow: a future collection emptied the bin today and stored
a destruction certificate for a handover that has not happened."""

from datetime import date, timedelta

import pytest

from casebridge import confidential_waste
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_collection_and_fill_refused_by_name(clinic):
    store = clinic["store"]
    waste_bin = confidential_waste.add_bin(
        store, ACTOR, code="CW-1", location_detail="CUPBOARD", capacity_litres=120
    )
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=90)
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=10, on=future)
    collection = confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on=future
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        confidential_waste.record_collection(
            store,
            ACTOR,
            collection["id"],
            outcome="collected",
            witnessed_by_staff_id=clinic["attorney"]["id"],
            certificate_ref="CERT-FUTURE",
            weight_grams=18_500,
            on=future,
        )
    detail = confidential_waste.bin_detail(store.conn, waste_bin["id"])
    assert detail["fill_percent"] == 90
    assert detail["last_emptied_on"] is None
    assert detail["scheduled_collection"]["collection_id"] == collection["id"]
    done = confidential_waste.record_collection(
        store,
        ACTOR,
        collection["id"],
        outcome="collected",
        witnessed_by_staff_id=clinic["attorney"]["id"],
        certificate_ref="CERT-TODAY",
        weight_grams=18_500,
        on=date.today().isoformat(),
    )
    assert done["status"] == "collected"
    detail = confidential_waste.bin_detail(store.conn, waste_bin["id"])
    assert detail["fill_percent"] == 0
    assert detail["last_emptied_on"] == date.today().isoformat()
