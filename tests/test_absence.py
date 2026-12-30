"""Staff absence: approval rules, cover conflicts, handover, report."""

import pytest

from casebridge import absence, intakes
from casebridge.errors import ConflictError, RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _request(clinic, **kw):
    kw.setdefault("staff_id", clinic["attorney"]["id"])
    kw.setdefault("starts_on", "2026-03-02")
    kw.setdefault("ends_on", "2026-03-13")
    return absence.request_absence(clinic["store"], ACTOR, **kw)


def test_request_validation_and_overlap(clinic):
    with pytest.raises(ValidationError):
        _request(clinic, ends_on="2026-03-01")
    with pytest.raises(ValidationError):
        _request(clinic, kind="holiday")
    first = _request(clinic)
    assert first["days"] == 12 and first["status"] == "requested"
    with pytest.raises(ConflictError):
        _request(clinic, starts_on="2026-03-10", ends_on="2026-03-20")
    with pytest.raises(RuleError):
        _request(
            clinic,
            starts_on="2026-05-01",
            ends_on="2026-05-02",
            cover_staff_id=clinic["attorney"]["id"],
        )


def test_approval_needs_supervisor_not_self_and_cover_for_long_absence(clinic):
    _, _, matter = make_matter(clinic)
    entry = _request(clinic)
    assert entry["impact"]["open_matters_led"][0]["id"] == matter["id"]
    store = clinic["store"]
    with pytest.raises(RuleError):  # attorney is not an approver role
        absence.decide_absence(
            store,
            ACTOR,
            entry["id"],
            decision="approved",
            approver_staff_id=clinic["attorney"]["id"],
            cover_required_days=5,
        )
    with pytest.raises(RuleError):  # 12 days + open matter, no cover named
        absence.decide_absence(
            store,
            ACTOR,
            entry["id"],
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
            cover_required_days=5,
        )
    approved = absence.decide_absence(
        store,
        ACTOR,
        entry["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_staff_id=clinic["supervisor"]["id"],
        cover_required_days=5,
        on="2026-02-20",
    )
    assert approved["status"] == "approved" and approved["phase"] == "upcoming"
    with pytest.raises(StateError):
        absence.decide_absence(
            store,
            ACTOR,
            entry["id"],
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
            cover_required_days=5,
        )


def test_approval_cover_threshold_is_clinic_choice(clinic):
    make_matter(clinic)
    entry = _request(clinic)  # 2026-03-02..2026-03-13 = 12 days, open matter led
    store = clinic["store"]
    supervisor_id = clinic["supervisor"]["id"]

    with pytest.raises(ValidationError, match="cover_required_days"):
        absence.decide_absence(
            store, ACTOR, entry["id"], decision="approved", approver_staff_id=supervisor_id
        )
    for invalid in (-1, 367, True, "11"):
        with pytest.raises(ValidationError, match="cover_required_days"):
            absence.decide_absence(
                store,
                ACTOR,
                entry["id"],
                decision="approved",
                approver_staff_id=supervisor_id,
                cover_required_days=invalid,
            )
    with pytest.raises(RuleError, match="cover"):
        absence.decide_absence(
            store,
            ACTOR,
            entry["id"],
            decision="approved",
            approver_staff_id=supervisor_id,
            cover_required_days=11,
        )
    approved = absence.decide_absence(
        store,
        ACTOR,
        entry["id"],
        decision="approved",
        approver_staff_id=supervisor_id,
        cover_required_days=12,
    )
    assert approved["status"] == "approved" and approved["cover_staff_id"] is None

    declined_entry = _request(clinic, starts_on="2026-04-01", ends_on="2026-04-02")
    declined = absence.decide_absence(
        store,
        ACTOR,
        declined_entry["id"],
        decision="declined",
        approver_staff_id=supervisor_id,
        decision_note="Clinic cover unavailable that week",
    )
    assert declined["status"] == "declined"


def test_cover_cannot_be_absent_themselves(clinic):
    store = clinic["store"]
    cover = intakes.add_staff(
        store, ACTOR, name="Jo Field", role="paralegal", languages="en", capacity=20
    )
    own = absence.request_absence(
        store, ACTOR, staff_id=cover["id"], starts_on="2026-03-02", ends_on="2026-03-06"
    )
    absence.decide_absence(
        store,
        ACTOR,
        own["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_required_days=5,
    )
    with pytest.raises(ConflictError):
        _request(clinic, starts_on="2026-03-04", ends_on="2026-03-05", cover_staff_id=cover["id"])


def test_decline_requires_note(clinic):
    entry = _request(clinic, ends_on="2026-03-04")
    with pytest.raises(ValidationError):
        absence.decide_absence(
            clinic["store"],
            ACTOR,
            entry["id"],
            decision="declined",
            approver_staff_id=clinic["supervisor"]["id"],
        )
    declined = absence.decide_absence(
        clinic["store"],
        ACTOR,
        entry["id"],
        decision="declined",
        approver_staff_id=clinic["supervisor"]["id"],
        decision_note="Clinic cover unavailable that week",
    )
    assert declined["status"] == "declined"


def test_handover_items_gate_completion(clinic):
    _, _, matter = make_matter(clinic)
    store = clinic["store"]
    entry = _request(clinic, ends_on="2026-03-04", cover_staff_id=clinic["supervisor"]["id"])
    absence.decide_absence(
        store,
        ACTOR,
        entry["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_required_days=5,
    )
    item = absence.add_handover_item(
        store,
        ACTOR,
        absence_id=entry["id"],
        title="Check filing deadline",
        matter_id=matter["id"],
        due_on="2026-03-03",
    )
    with pytest.raises(RuleError):  # cannot complete before end passes
        absence.transition_absence(
            store, ACTOR, entry["id"], to_status="completed", on="2026-03-04"
        )
    with pytest.raises(RuleError):  # open handover item blocks
        absence.transition_absence(
            store, ACTOR, entry["id"], to_status="completed", on="2026-03-05"
        )
    with pytest.raises(ValidationError):
        absence.resolve_handover_item(store, ACTOR, item["id"], to_status="done")
    absence.resolve_handover_item(
        store, ACTOR, item["id"], to_status="done", evidence="Cover briefed", on="2026-03-03"
    )
    done = absence.transition_absence(
        store, ACTOR, entry["id"], to_status="completed", on="2026-03-05"
    )
    assert done["status"] == "completed" and done["handover_open"] == 0
    with pytest.raises(StateError):
        absence.add_handover_item(store, ACTOR, absence_id=entry["id"], title="Late")


def test_absence_report_posture(clinic):
    store = clinic["store"]
    current = _request(clinic, starts_on="2026-02-01", ends_on="2026-02-03")
    absence.decide_absence(
        store,
        ACTOR,
        current["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_required_days=5,
    )
    upcoming = absence.request_absence(
        store,
        ACTOR,
        staff_id=clinic["supervisor"]["id"],
        starts_on="2026-02-10",
        ends_on="2026-02-11",
        kind="training",
        cover_staff_id=clinic["attorney"]["id"],
    )
    # Supervisor cannot self-approve; coordinator-role approver needed.
    coordinator = intakes.add_staff(
        store, ACTOR, name="Kim Ade", role="coordinator", languages="en", capacity=20
    )
    absence.decide_absence(
        store,
        ACTOR,
        upcoming["id"],
        decision="approved",
        approver_staff_id=coordinator["id"],
        cover_required_days=5,
    )
    item = absence.add_handover_item(
        store, ACTOR, absence_id=current["id"], title="Urgent check", due_on="2026-02-01"
    )
    report = absence.absence_report(store, as_of="2026-02-02")
    assert report["totals"]["currently_absent"] == 1
    assert report["totals"]["upcoming_30d"] == 1
    assert report["totals"]["uncovered"] == 1
    assert report["totals"]["overdue_handover_items"] == 1
    assert report["overdue_handover_items"][0]["id"] == item["id"]
    assert report["approved_days_by_kind"] == {"annual": 3, "training": 2}
    assert report["cover_load"] == {str(clinic["attorney"]["id"]): 1}
    listed = absence.list_absences(store, staff_id=clinic["attorney"]["id"], as_of="2026-02-02")
    assert listed[0]["phase"] == "current"
