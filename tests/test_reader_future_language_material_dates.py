"""Future-dated language material and request steps are refused by name.

Hand calculation: one published leaflet reviewed 400 days ago with
its next review due 35 days ago, so today's list shows exactly 1
review-overdue material. Republishing it with a review dated 17
days ahead, adding a second published leaflet reviewed 17 days
ahead, logging a request dated 17 days ahead, or fulfilling a
request logged 10 days ago with a date 17 days ahead must not clear
the overdue review, publish a material, or fulfil the request
today; nothing is recorded on a refused date. The next review due
date stays a plan and may be future. The same steps dated today
record once: the leaflet reviewed today with a review due 365 days
ahead is no longer overdue, and the request fulfilled today waited
exactly 10 days, so the fulfilment rate is 10000 bp and the mean
wait is 10.0 days.
"""

from datetime import date, timedelta

import pytest

from casebridge import language_materials
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_language_material_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    material = language_materials.add_material(
        store,
        ACTOR,
        title="Housing rights",
        language="ar",
        status="published",
        reviewed_on=(today - timedelta(days=400)).isoformat(),
        review_due_on=(today - timedelta(days=35)).isoformat(),
    )
    listed = language_materials.list_materials(store)
    assert len(listed) == 1
    assert listed[0]["review_overdue"] is True

    with pytest.raises(ValidationError, match="reviewed_on cannot be in the future"):
        language_materials.add_material(
            store,
            ACTOR,
            title="Benefits guide",
            language="es",
            status="published",
            reviewed_on=future,
            review_due_on=(today + timedelta(days=382)).isoformat(),
        )
    assert len(language_materials.list_materials(store)) == 1

    language_materials.transition_material(store, ACTOR, material["id"], to_status="under_review")
    with pytest.raises(ValidationError, match="reviewed_on cannot be in the future"):
        language_materials.transition_material(
            store,
            ACTOR,
            material["id"],
            to_status="published",
            reviewed_on=future,
            review_due_on=(today + timedelta(days=382)).isoformat(),
        )
    refused = language_materials.list_materials(store)[0]
    assert refused["status"] == "under_review"
    assert refused["reviewed_on"] == (today - timedelta(days=400)).isoformat()

    republished = language_materials.transition_material(
        store,
        ACTOR,
        material["id"],
        to_status="published",
        reviewed_on=today.isoformat(),
        review_due_on=(today + timedelta(days=365)).isoformat(),
    )
    assert republished["status"] == "published"
    assert republished["reviewed_on"] == today.isoformat()
    assert language_materials.list_materials(store)[0]["review_overdue"] is False

    with pytest.raises(ValidationError, match="requested_on cannot be in the future"):
        language_materials.log_request(store, ACTOR, language="ar", requested_on=future)
    assert language_materials.list_requests(store) == []

    request = language_materials.log_request(
        store, ACTOR, language="ar", requested_on=(today - timedelta(days=10)).isoformat()
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        language_materials.transition_request(
            store, ACTOR, request["id"], to_status="fulfilled", on=future
        )
    refused_request = language_materials.list_requests(store)[0]
    assert refused_request["status"] == "open"
    assert refused_request["fulfilled_on"] is None
    assert refused_request["wait_days"] == 10

    fulfilled = language_materials.transition_request(
        store, ACTOR, request["id"], to_status="fulfilled", on=today.isoformat()
    )
    assert fulfilled["status"] == "fulfilled"
    assert fulfilled["fulfilled_on"] == today.isoformat()
    report = language_materials.language_report(store)
    assert report["requests"] == {
        "open": 0,
        "fulfilled": 1,
        "unmet": 0,
        "fulfilment_rate_bp": 10000,
        "mean_wait_days": 10.0,
    }
    assert report["materials_review_overdue"] == []
