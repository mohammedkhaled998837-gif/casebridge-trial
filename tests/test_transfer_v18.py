"""Schema v18 export/import round trip and pre-v18 bundle import."""

from casebridge import original_documents, petty_cash, supplies, training_bookings, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, make_person

ROUND17_TABLES = (
    "petty_floats",
    "petty_transactions",
    "petty_reconciliations",
    "supply_items",
    "supply_movements",
    "supply_counts",
    "training_courses",
    "course_bookings",
    "original_documents",
    "document_custody_events",
)


def _seed(clinic):
    store = clinic["store"]
    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PC1",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=20_000,
        opened_on="2026-12-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-12-01",
    )
    petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=10_000,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-12-05",
    )
    item = supplies.add_item(
        store, ACTOR, code="PAPER-A4", name="A4 paper", reorder_level=5, target_level=20
    )
    supplies.record_movement(
        store, ACTOR, item_id=item["id"], kind="receipt", quantity=12, occurred_on="2026-12-01"
    )
    supplies.count_item(
        store,
        ACTOR,
        item_id=item["id"],
        counted_qty=12,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-12-05",
    )
    course = training_bookings.add_course(
        store,
        ACTOR,
        code="ADV-1",
        title="Advocacy",
        starts_on="2027-01-10",
        ends_on="2027-01-11",
        capacity=2,
    )
    training_bookings.transition_course(store, ACTOR, course["id"], to_status="open")
    training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on="2026-12-20",
    )
    person = make_person(store)
    original_documents.register_document(
        store,
        ACTOR,
        reference="ORIG-1",
        kind="passport",
        received_by_staff_id=clinic["attorney"]["id"],
        storage_location="Safe shelf 2",
        person_id=person["id"],
        received_on="2026-12-01",
        due_return_on="2026-12-10",
    )


def test_v18_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND17_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND17_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            petty_cash.petty_report(target, as_of="2026-12-20", reconcile_stale_days=10)["totals"][
                "balance_cents"
            ]
            == 10_000
        )
        assert supplies.supplies_report(target, as_of="2026-12-20")["totals"]["items"] == 1
        assert (
            training_bookings.training_report(target, as_of="2026-12-20")["totals"]["booked"] == 1
        )
        assert (
            original_documents.originals_report(target, as_of="2026-12-05")["totals"]["held"] == 1
        )
    finally:
        target.close()


def test_v17_bundle_imports_with_pettycash_training_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 17
    for table in ROUND17_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND17_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
