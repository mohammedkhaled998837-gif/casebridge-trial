"""First aid: check gating, restock after use, AED expiry, coverage."""

import pytest

from casebridge import first_aid
from casebridge.errors import StateError, ValidationError
from tests.conftest import ACTOR


def _kit(clinic, **overrides):
    kwargs = {"code": "KIT-1", "kind": "kit", "check_interval_days": 30}
    kwargs.update(overrides)
    return first_aid.add_equipment(clinic["store"], ACTOR, **kwargs)


def test_fail_takes_out_of_service_pass_returns(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    kit = _kit(clinic)
    assert kit["check_overdue"] is True  # never checked
    failed = first_aid.record_check(
        store,
        ACTOR,
        kit["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-12-01",
        missing_items="bandages",
    )
    assert failed["status"] == "out_of_service"
    assert failed["ready"] is False
    passed = first_aid.record_check(
        store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-12-02"
    )
    assert passed["status"] == "in_service"
    assert passed["ready"] is True
    assert passed["next_check_due_on"] == "2027-01-01"


def test_pass_cannot_list_missing_fail_must(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    kit = _kit(clinic)
    with pytest.raises(ValidationError):
        first_aid.record_check(
            store,
            ACTOR,
            kit["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            missing_items="bandages",
        )
    with pytest.raises(ValidationError):
        first_aid.record_check(store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="fail")


def test_use_requires_restock_check(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    kit = _kit(clinic)
    first_aid.record_check(
        store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-12-01"
    )
    used = first_aid.record_use(
        store, ACTOR, kit["id"], reported_by_staff_id=staff, used_on="2026-12-02"
    )
    assert used["ready"] is False
    checked = first_aid.record_check(
        store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-12-03"
    )
    assert checked["ready"] is False  # pass without restock does not clear the flag
    restocked = first_aid.record_check(
        store,
        ACTOR,
        kit["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-12-04",
        restocked=True,
    )
    assert restocked["ready"] is True


def test_aed_expiry_fields_only_for_aed(clinic):
    with pytest.raises(ValidationError):
        _kit(clinic, pads_expiry_on="2027-01-01")
    aed = _kit(
        clinic,
        code="AED-1",
        kind="aed",
        pads_expiry_on="2026-11-01",
        battery_expiry_on="2028-01-01",
    )
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    first_aid.record_check(
        store, ACTOR, aed["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-12-01"
    )
    report = first_aid.first_aid_report(store, as_of="2026-12-02")
    entry = [e for e in report["equipment"] if e["code"] == "AED-1"][0]
    assert entry["pads_expired"] is True
    assert entry["ready"] is False


def test_retired_cannot_be_checked(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    kit = _kit(clinic)
    first_aid.retire_equipment(store, ACTOR, kit["id"], note="replaced")
    with pytest.raises(StateError):
        first_aid.record_check(store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass")


def test_record_use_returns_equipment_not_use_id(clinic):
    # Regression: the audit entry is for the use (child) row, but the
    # returned detail is the equipment (parent); with distinct ids a
    # missing detail_id returned the wrong equipment.
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    _kit(clinic)
    second = _kit(clinic, code="KIT-2")
    used = first_aid.record_use(
        store, ACTOR, second["id"], reported_by_staff_id=staff, used_on="2026-12-02"
    )
    assert used["id"] == second["id"]
    assert used["code"] == "KIT-2"
    rows = store.conn.execute(
        "SELECT entity, entity_id FROM audit_log WHERE action = 'first_aid.use'"
    ).fetchall()
    assert [(row["entity"], row["entity_id"]) for row in rows] == [("first_aid_uses", 1)]
    assert second["id"] != 1
