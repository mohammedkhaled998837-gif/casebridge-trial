"""Schema v21 export/import round trip and pre-v21 bundle import."""

from casebridge import first_aid, post_room, transfer, utilities, visitor_log
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND20_TABLES = (
    "visitor_visits",
    "mail_dispatches",
    "franking_credits",
    "first_aid_equipment",
    "first_aid_checks",
    "first_aid_uses",
    "utility_meters",
    "meter_readings",
    "utility_bills",
)


def _seed(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    visitor_log.sign_in(
        store,
        ACTOR,
        host_staff_id=staff,
        visitor_name="Jo Visitor",
        badge_code="B1",
        signed_in_at="2026-12-26T09:00:00+00:00",
        expected_out_at="2026-12-26T10:00:00+00:00",
    )
    post_room.top_up_franking(
        store, ACTOR, topped_up_by_staff_id=staff, amount_cents=1000, topped_up_on="2026-12-01"
    )
    dispatch = post_room.prepare_dispatch(
        store,
        ACTOR,
        code="M1",
        prepared_by_staff_id=staff,
        service="franked",
        postage_cents=150,
        expected_delivery_on="2026-12-05",
    )
    post_room.send_dispatch(store, ACTOR, dispatch["id"], sent_by_staff_id=staff, on="2026-12-02")
    kit = first_aid.add_equipment(store, ACTOR, code="KIT-1")
    first_aid.record_check(
        store, ACTOR, kit["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-12-01"
    )
    first_aid.record_use(store, ACTOR, kit["id"], reported_by_staff_id=staff, used_on="2026-12-02")
    meter = utilities.add_meter(
        store, ACTOR, code="ELEC-1", tariff_cents_per_unit=25, standing_charge_cents_per_day=50
    )
    utilities.record_reading(
        store,
        ACTOR,
        meter["id"],
        recorded_by_staff_id=staff,
        reading_value=1000,
        read_on="2026-11-01",
    )
    utilities.add_bill(
        store,
        ACTOR,
        meter["id"],
        period_start="2026-11-01",
        period_end="2026-11-30",
        billed_units=200,
        billed_cost_cents=7000,
        due_on="2026-12-15",
    )


def test_v21_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND20_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND20_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            visitor_log.visitor_report(target, as_of="2026-12-26T09:30:00+00:00")["totals"][
                "on_site"
            ]
            == 1
        )
        assert post_room.post_report(target)["franking_balance_cents"] == 850
        assert (
            first_aid.first_aid_report(target, as_of="2026-12-03")["totals"]["restock_required"]
            == 1
        )
        assert utilities.utilities_report(target)["totals"]["bills"] == 1
    finally:
        target.close()


def test_v20_bundle_imports_with_visitors_utilities_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 20
    for table in ROUND20_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND20_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
