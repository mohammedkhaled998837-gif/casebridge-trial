"""Future-dated original-document custody movements are refused.

Hand calculation: one passport received 9 days ago and due back in
5 days is held for exactly 9 days today, is not overdue, and has one
custody event. Future receipt, move, return, loss and recovery dates
record nothing and change neither status, location nor event count.
The future due-return date itself is a plan and stays accepted.
Loss, recovery and return today then add one event each: 1 -> 2 -> 3
-> 4 events, ending returned.
"""

from datetime import date, timedelta

import pytest

from casebridge import original_documents
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def test_future_custody_movements_record_nothing(clinic):
    store = clinic["store"]
    attorney_id = clinic["attorney"]["id"]
    supervisor_id = clinic["supervisor"]["id"]
    _person, _intake, matter = make_matter(clinic)
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        original_documents.register_document(
            store,
            ACTOR,
            reference="ORIG-FUTURE",
            kind="passport",
            received_by_staff_id=attorney_id,
            storage_location="Safe A",
            matter_id=matter["id"],
            received_on=future,
            due_return_on=(today + timedelta(days=24)).isoformat(),
        )
    assert original_documents.list_documents(store) == []

    document = original_documents.register_document(
        store,
        ACTOR,
        reference="ORIG-2202",
        kind="passport",
        received_by_staff_id=attorney_id,
        storage_location="Safe A",
        matter_id=matter["id"],
        received_on=(today - timedelta(days=9)).isoformat(),
        due_return_on=(today + timedelta(days=5)).isoformat(),
    )
    report = original_documents.originals_report(store, as_of=today.isoformat())
    assert report["documents"][0]["days_held"] == 9
    assert report["totals"] == {
        "documents": 1,
        "held": 1,
        "returned": 0,
        "lost": 0,
        "overdue_returns": 0,
        "long_held": 0,
    }

    future_moves = [
        lambda: original_documents.move_document(
            store, ACTOR, document["id"], staff_id=attorney_id, storage_location="Safe B", on=future
        ),
        lambda: original_documents.return_document(
            store,
            ACTOR,
            document["id"],
            staff_id=attorney_id,
            returned_to="Sam Lee",
            identity_checked=True,
            on=future,
        ),
        lambda: original_documents.report_lost(
            store,
            ACTOR,
            document["id"],
            staff_id=supervisor_id,
            note="Missing from safe",
            on=future,
        ),
    ]
    for move in future_moves:
        with pytest.raises(ValidationError, match="on cannot be in the future"):
            move()

    held = original_documents.list_documents(store)[0]
    assert held["status"] == "held"
    assert held["storage_location"] == "Safe A"
    assert held["event_count"] == 1

    lost = original_documents.report_lost(
        store,
        ACTOR,
        document["id"],
        staff_id=supervisor_id,
        note="Missing from safe",
        on=today.isoformat(),
    )
    assert lost["status"] == "lost"
    assert lost["event_count"] == 2

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        original_documents.report_found(
            store, ACTOR, document["id"], staff_id=attorney_id, storage_location="Safe C", on=future
        )
    still_lost = original_documents.list_documents(store)[0]
    assert still_lost["status"] == "lost"
    assert still_lost["storage_location"] == "Safe A"
    assert still_lost["event_count"] == 2

    found = original_documents.report_found(
        store,
        ACTOR,
        document["id"],
        staff_id=attorney_id,
        storage_location="Safe C",
        on=today.isoformat(),
    )
    assert found["status"] == "held"
    assert found["storage_location"] == "Safe C"
    assert found["event_count"] == 3

    returned = original_documents.return_document(
        store,
        ACTOR,
        document["id"],
        staff_id=attorney_id,
        returned_to="Sam Lee",
        identity_checked=True,
        on=today.isoformat(),
    )
    assert returned["status"] == "returned"
    assert returned["event_count"] == 4
