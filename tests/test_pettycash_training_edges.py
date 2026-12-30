"""pettycash training edges: attention, CSV privacy, health counts."""

from conftest import CHOICES

from casebridge import (
    attention,
    csv_import,
    observability,
    original_documents,
    petty_cash,
    supplies,
)
from tests.conftest import ACTOR, make_person


def _seed(clinic):
    store = clinic["store"]
    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PC1",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=20_000,
        opened_on="2026-11-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-11-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=1_000,
        description="Sam Lee bus fare",
        receipt_ref="SECRET-R",
        occurred_on="2026-11-02",
    )
    petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=8_500,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-11-05",
    )
    item = supplies.add_item(
        store,
        ACTOR,
        code="TONER",
        name="Toner",
        category="printing",
        reorder_level=2,
        target_level=6,
    )
    supplies.record_movement(
        store,
        ACTOR,
        item_id=item["id"],
        kind="receipt",
        quantity=1,
        occurred_on="2026-11-01",
        reference="SECRET-PO",
        reason="secret reason",
    )
    supplies.record_movement(
        store, ACTOR, item_id=item["id"], kind="issue", quantity=1, occurred_on="2026-11-03"
    )
    person = make_person(store)
    original_documents.register_document(
        store,
        ACTOR,
        reference="ORIG-1",
        kind="passport",
        description="Sam Lee passport",
        received_by_staff_id=clinic["attorney"]["id"],
        storage_location="Safe shelf 2",
        person_id=person["id"],
        received_on="2026-11-01",
        due_return_on="2026-11-10",
    )
    return petty, item


def test_attention_surfaces_pettycash_training(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-12-20", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("petty_cash", "high") in areas
    assert ("supplies", "medium") in areas
    assert ("originals", "high") in areas
    messages = " ".join(item["message"] for item in report["items"])
    assert "Sam Lee" not in messages
    assert "Safe shelf" not in messages


def test_csv_exports_exclude_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    for entity, forbidden in (
        ("petty_transactions", ("Sam Lee", "SECRET-R", "description")),
        ("supply_movements", ("SECRET-PO", "secret reason", "reference")),
        ("original_documents", ("Sam Lee", "Safe shelf", "storage_location")),
        ("document_custody_events", ("Safe shelf", "location")),
    ):
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (entity, needle)


def test_health_counts_pettycash_training(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 46
    assert health["active_petty_floats"] == 1
    assert health["petty_balance_cents"] == 9_000
    assert health["petty_unresolved_variances"] == 1
    assert health["supply_items_below_reorder"] == 1
    assert health["originals_held"] == 1
    assert health["originals_overdue_return"] == 1
    assert health["counts"]["original_documents"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_originals_overdue_return 1" in metrics
