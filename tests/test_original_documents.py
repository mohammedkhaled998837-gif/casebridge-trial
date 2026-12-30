"""Original-documents custody, identity-checked return and overdue."""

import pytest

from casebridge import original_documents
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _document(clinic):
    _person, _intake, matter = make_matter(clinic)
    return original_documents.register_document(
        clinic["store"],
        ACTOR,
        reference="ORIG-1",
        kind="passport",
        received_by_staff_id=clinic["attorney"]["id"],
        storage_location="Safe shelf 2",
        matter_id=matter["id"],
        received_on="2026-12-01",
        due_return_on="2026-12-10",
    )


def test_register_move_return(clinic):
    document = _document(clinic)
    store = clinic["store"]
    assert document["status"] == "held"
    assert document["event_count"] == 1
    moved = original_documents.move_document(
        store,
        ACTOR,
        document["id"],
        staff_id=clinic["supervisor"]["id"],
        storage_location="Safe shelf 3",
        on="2026-12-02",
    )
    assert moved["storage_location"] == "Safe shelf 3"
    with pytest.raises(ValidationError):
        original_documents.return_document(
            store,
            ACTOR,
            document["id"],
            staff_id=clinic["attorney"]["id"],
            returned_to="Sam Lee",
            on="2026-12-05",
        )
    returned = original_documents.return_document(
        store,
        ACTOR,
        document["id"],
        staff_id=clinic["attorney"]["id"],
        returned_to="Sam Lee",
        identity_checked=True,
        on="2026-12-05",
    )
    assert returned["status"] == "returned"
    assert returned["event_count"] == 3
    with pytest.raises(StateError):
        original_documents.move_document(
            store,
            ACTOR,
            document["id"],
            staff_id=clinic["attorney"]["id"],
            storage_location="Elsewhere",
        )


def test_overdue_and_lost_found(clinic):
    document = _document(clinic)
    store = clinic["store"]
    report = original_documents.originals_report(store, as_of="2026-12-15")
    assert report["totals"]["overdue_returns"] == 1
    assert report["overdue_returns"][0]["days_overdue"] == 5
    # Report entries never carry storage location or description.
    assert "storage_location" not in report["documents"][0]
    with pytest.raises(RuleError):
        original_documents.report_lost(
            store, ACTOR, document["id"], staff_id=clinic["attorney"]["id"], note="Cannot find it"
        )
    lost = original_documents.report_lost(
        store,
        ACTOR,
        document["id"],
        staff_id=clinic["supervisor"]["id"],
        note="Missing from safe",
        on="2026-12-16",
    )
    assert lost["status"] == "lost"
    found = original_documents.report_found(
        store,
        ACTOR,
        document["id"],
        staff_id=clinic["attorney"]["id"],
        storage_location="Safe shelf 1",
        on="2026-12-17",
    )
    assert found["status"] == "held"
    assert original_documents.list_documents(store, status="held")[0]["reference"] == "ORIG-1"


def test_link_required(clinic):
    with pytest.raises(ValidationError):
        original_documents.register_document(
            clinic["store"],
            ACTOR,
            reference="ORIG-2",
            kind="deed",
            received_by_staff_id=clinic["attorney"]["id"],
            storage_location="Safe",
        )
