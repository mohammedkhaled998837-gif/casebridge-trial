"""Assets: custody events, disposal approval, servicing, stocktakes."""

import pytest

from casebridge import assets
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _asset(clinic, **kw):
    kw.setdefault("tag", "LT-001")
    kw.setdefault("name", "Intake laptop")
    kw.setdefault("category", "laptop")
    kw.setdefault("acquired_on", "2026-01-05")
    kw.setdefault("purchase_cents", 120_000)
    kw.setdefault("warranty_until", "2027-01-05")
    kw.setdefault("service_due_on", "2026-07-05")
    return assets.add_asset(clinic["store"], ACTOR, **kw)


def test_register_assign_return_events(clinic):
    asset = _asset(clinic, tag="lt-001")
    assert asset["tag"] == "LT-001" and asset["status"] == "in_stock"
    with pytest.raises(RuleError):
        _asset(clinic)
    with pytest.raises(ValidationError):
        _asset(clinic, tag="x")
    store = clinic["store"]
    assigned = assets.assign_asset(
        store, ACTOR, asset["id"], staff_id=clinic["attorney"]["id"], on="2026-01-10"
    )
    assert assigned["status"] == "assigned"
    assert [e["kind"] for e in assigned["events"]] == ["registered", "assigned"]
    with pytest.raises(StateError):
        assets.assign_asset(
            store, ACTOR, asset["id"], staff_id=clinic["supervisor"]["id"], on="2026-01-11"
        )
    returned = assets.return_asset(
        store, ACTOR, asset["id"], on="2026-02-01", condition="fair", location="Office cupboard"
    )
    assert returned["status"] == "in_stock"
    assert returned["custodian_staff_id"] is None
    assert returned["condition"] == "fair"
    with pytest.raises(StateError):
        assets.return_asset(store, ACTOR, asset["id"], on="2026-02-02")


def test_repair_service_and_flags(clinic):
    asset = _asset(clinic)
    store = clinic["store"]
    listed = assets.list_assets(store, as_of="2026-07-10")[0]
    assert listed["service_overdue"] and not listed["warranty_expired"]
    repairing = assets.transition_asset(
        store, ACTOR, asset["id"], to_status="in_repair", on="2026-07-11", note="Battery fault"
    )
    assert repairing["status"] == "in_repair"
    with pytest.raises(StateError):  # cannot assign from repair
        assets.assign_asset(
            store, ACTOR, asset["id"], staff_id=clinic["attorney"]["id"], on="2026-07-12"
        )
    serviced = assets.record_service(
        store,
        ACTOR,
        asset["id"],
        on="2026-07-15",
        next_service_due_on="2027-01-15",
        note="Battery replaced",
    )
    assert serviced["status"] == "in_stock"
    assert serviced["last_service_on"] == "2026-07-15"
    assert not serviced["service_overdue"]
    with pytest.raises(ValidationError):
        assets.record_service(
            store, ACTOR, asset["id"], on="2026-07-16", next_service_due_on="2026-07-16"
        )


def test_lost_found_and_disposal_approval(clinic):
    asset = _asset(clinic, custodian_staff_id=clinic["attorney"]["id"])
    store = clinic["store"]
    assert asset["status"] == "assigned"
    with pytest.raises(ValidationError):  # lost needs a note
        assets.transition_asset(store, ACTOR, asset["id"], to_status="lost", on="2026-03-01")
    lost = assets.transition_asset(
        store, ACTOR, asset["id"], to_status="lost", on="2026-03-01", note="Left on train"
    )
    assert lost["status"] == "lost"
    found = assets.transition_asset(
        store, ACTOR, asset["id"], to_status="in_stock", on="2026-03-05"
    )
    assert found["status"] == "in_stock" and found["custodian_staff_id"] is None
    with pytest.raises(ValidationError):  # disposal needs approver
        assets.transition_asset(
            store, ACTOR, asset["id"], to_status="disposed", on="2026-04-01", note="Beyond repair"
        )
    with pytest.raises(RuleError):  # attorney cannot approve disposal
        assets.transition_asset(
            store,
            ACTOR,
            asset["id"],
            to_status="disposed",
            on="2026-04-01",
            note="Beyond repair",
            approved_by_staff_id=clinic["attorney"]["id"],
        )
    disposed = assets.transition_asset(
        store,
        ACTOR,
        asset["id"],
        to_status="disposed",
        on="2026-04-01",
        note="Beyond repair, wiped and recycled",
        approved_by_staff_id=clinic["supervisor"]["id"],
    )
    assert disposed["status"] == "disposed"
    assert disposed["events"][-1]["kind"] == "disposed"


def test_stocktake_discrepancies_and_report(clinic):
    first = _asset(clinic)
    second = _asset(clinic, tag="PH-002", name="Clinic phone", category="phone")
    _asset(clinic, tag="OLD-003", name="Old printer", category="printer")
    store = clinic["store"]
    assets.transition_asset(
        store,
        ACTOR,
        3,
        to_status="disposed",
        on="2026-02-01",
        note="Recycled",
        approved_by_staff_id=clinic["supervisor"]["id"],
    )
    audit = assets.create_audit(
        store,
        ACTOR,
        title="Spring stocktake",
        lead_staff_id=clinic["supervisor"]["id"],
        started_on="2026-03-01",
        due_on="2026-03-15",
    )
    assert audit["item_count"] == 2  # disposed asset excluded
    items = {i["asset_id"]: i for i in audit["items"]}
    with pytest.raises(RuleError):  # cannot complete with unchecked items
        assets.resolve_audit(store, ACTOR, audit["id"], status="completed", on="2026-03-10")
    assets.check_audit_item(store, ACTOR, items[first["id"]]["id"], result="seen", on="2026-03-10")
    with pytest.raises(ValidationError):
        assets.check_audit_item(
            store, ACTOR, items[second["id"]]["id"], result="damaged", on="2026-03-10"
        )
    checked = assets.check_audit_item(
        store, ACTOR, items[second["id"]]["id"], result="missing", on="2026-03-10"
    )
    assert len(checked["discrepancies"]) == 1
    completed = assets.resolve_audit(store, ACTOR, audit["id"], status="completed", on="2026-03-12")
    assert completed["status"] == "completed"
    with pytest.raises(StateError):
        assets.check_audit_item(
            store, ACTOR, items[first["id"]]["id"], result="seen", on="2026-03-13"
        )
    report = assets.assets_report(store, as_of="2026-07-10")
    assert report["totals"]["live"] == 2
    assert report["totals"]["disposed"] == 1
    assert report["totals"]["audit_discrepancies"] == 1
    assert report["totals"]["service_overdue"] == 2
    earlier = assets.assets_report(store, as_of="2026-01-31")
    assert earlier["totals"]["live_value_cents"] == 360000
    assert earlier["totals"]["disposed"] == 0
    assert assets.assets_report(store, as_of="2026-03-09")["totals"]["audit_discrepancies"] == 0
