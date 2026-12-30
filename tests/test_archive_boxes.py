"""Archive boxes: retrieval cycle, legal hold, gated destruction."""

import pytest

from casebridge import archive_boxes
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _box(clinic, **overrides):
    kwargs = {
        "code": "BOX-1",
        "sealed_on": "2020-01-15",
        "retention_review_on": "2026-01-15",
        "file_count": 40,
        "location_detail": "vault row 7",
    }
    kwargs.update(overrides)
    return archive_boxes.add_box(clinic["store"], ACTOR, **kwargs)


def test_retrieval_cycle(clinic):
    store = clinic["store"]
    box = _box(clinic)
    retrieval = archive_boxes.request_retrieval(
        store,
        ACTOR,
        box_id=box["id"],
        requested_by_staff_id=clinic["attorney"]["id"],
        requested_on="2026-12-01",
        due_back_on="2026-12-15",
    )
    with pytest.raises(RuleError):
        archive_boxes.request_retrieval(
            store,
            ACTOR,
            box_id=box["id"],
            requested_by_staff_id=clinic["attorney"]["id"],
            requested_on="2026-12-02",
            due_back_on="2026-12-20",
        )
    archive_boxes.record_retrieval(
        store, ACTOR, retrieval["id"], outcome="received", on="2026-12-03"
    )
    assert archive_boxes.list_boxes(store, as_of="2026-12-20")[0]["status"] == "retrieved"
    report = archive_boxes.archive_report(store, as_of="2026-12-20")
    assert report["totals"]["overdue_returns"] == 1
    assert "vault row 7" not in str(report)
    archive_boxes.record_retrieval(
        store, ACTOR, retrieval["id"], outcome="returned", on="2026-12-21"
    )
    assert archive_boxes.list_boxes(store)[0]["status"] == "stored"
    with pytest.raises(StateError):
        archive_boxes.record_retrieval(store, ACTOR, retrieval["id"], outcome="returned")


def test_destruction_gates(clinic):
    store = clinic["store"]
    held = _box(clinic, code="BOX-HELD", legal_hold=True)
    with pytest.raises(RuleError):
        archive_boxes.destroy_box(
            store, ACTOR, held["id"], destruction_ref="CERT-1", on="2026-12-01"
        )
    archive_boxes.set_legal_hold(store, ACTOR, held["id"], legal_hold=False)
    destroyed = archive_boxes.destroy_box(
        store, ACTOR, held["id"], destruction_ref="CERT-1", on="2026-12-01"
    )
    assert destroyed["status"] == "destroyed"
    early = _box(clinic, code="BOX-EARLY", retention_review_on="2030-01-15")
    with pytest.raises(RuleError):
        archive_boxes.destroy_box(
            store, ACTOR, early["id"], destruction_ref="CERT-2", on="2026-12-01"
        )
    report = archive_boxes.archive_report(store, as_of="2026-12-01")
    assert "CERT-1" not in str(report)
    assert report["totals"]["destroyed"] == 1


def test_review_must_follow_sealing(clinic):
    with pytest.raises(ValidationError):
        _box(clinic, retention_review_on="2019-01-15")


def test_extend_retention_only_later(clinic):
    store = clinic["store"]
    box = _box(clinic)
    extended = archive_boxes.extend_retention(
        store, ACTOR, box["id"], retention_review_on="2027-01-15", note="hold review"
    )
    assert extended["retention_review_on"] == "2027-01-15"
    with pytest.raises(ValidationError):
        archive_boxes.extend_retention(
            store, ACTOR, box["id"], retention_review_on="2026-06-15", note="earlier"
        )
