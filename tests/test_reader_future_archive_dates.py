"""Future-dated archive movements are refused by name (money-seven case 3).

Hand calculation: a box sealed 2020-01-15 with retention review 10 days
from today is not review-due today, so destruction today must refuse;
dating the destruction 17 days ahead must also refuse by name and leave
the box stored, instead of destroying it today past its retention gate.
"""

from datetime import date, timedelta

import pytest

from casebridge import archive_boxes
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_archive_movements_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    box = archive_boxes.add_box(
        store,
        ACTOR,
        code="BOX-1",
        sealed_on="2020-01-15",
        retention_review_on=(today + timedelta(days=10)).isoformat(),
        file_count=40,
    )
    assert box["review_due"] is False
    with pytest.raises(ValidationError, match="sealed_on cannot be in the future"):
        archive_boxes.add_box(
            store,
            ACTOR,
            code="BOX-2",
            sealed_on=future,
            retention_review_on=(today + timedelta(days=400)).isoformat(),
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        archive_boxes.destroy_box(store, ACTOR, box["id"], destruction_ref="D1", on=future)
    with pytest.raises(ValidationError, match="requested_on cannot be in the future"):
        archive_boxes.request_retrieval(
            store,
            ACTOR,
            box_id=box["id"],
            requested_by_staff_id=clinic["attorney"]["id"],
            requested_on=future,
            due_back_on=(today + timedelta(days=31)).isoformat(),
        )
    retrieval = archive_boxes.request_retrieval(
        store,
        ACTOR,
        box_id=box["id"],
        requested_by_staff_id=clinic["attorney"]["id"],
        requested_on=today.isoformat(),
        due_back_on=(today + timedelta(days=14)).isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        archive_boxes.record_retrieval(store, ACTOR, retrieval["id"], outcome="received", on=future)
    boxes = archive_boxes.list_boxes(store)
    assert [(b["code"], b["status"]) for b in boxes] == [("BOX-1", "stored")]
    received = archive_boxes.record_retrieval(
        store, ACTOR, retrieval["id"], outcome="received", on=today.isoformat()
    )
    assert received["status"] == "received"
