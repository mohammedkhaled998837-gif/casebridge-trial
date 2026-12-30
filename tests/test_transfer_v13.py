"""Schema v13 export/import round trip and pre-v13 bundle import."""

from casebridge import absence, correspondence, policies, procurement, procurement_orders, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter

ROUND12_TABLES = (
    "staff_absences",
    "absence_handover_items",
    "correspondence_items",
    "policies",
    "policy_acknowledgements",
    "suppliers",
    "supplier_contracts",
    "purchase_orders",
    "supplier_invoices",
)


def test_v13_round_trip(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    entry = absence.request_absence(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        starts_on="2026-03-02",
        ends_on="2026-03-04",
        cover_staff_id=clinic["supervisor"]["id"],
    )
    absence.add_handover_item(
        store, ACTOR, absence_id=entry["id"], title="Diary", matter_id=matter["id"]
    )
    correspondence.add_item(
        store,
        ACTOR,
        direction="inbound",
        counterparty="Agency",
        subject="Letter",
        matter_id=matter["id"],
        reference="A-1",
    )
    policy = policies.add_policy(
        store, ACTOR, code="OPS-01", title="Files", owner_staff_id=clinic["attorney"]["id"]
    )
    policies.submit_policy(store, ACTOR, policy["id"])
    policies.approve_policy(
        store,
        ACTOR,
        policy["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        effective_on="2026-02-01",
        review_due_on="2027-02-01",
        on="2026-01-20",
    )
    policies.acknowledge_policy(
        store, ACTOR, policy["id"], staff_id=clinic["attorney"]["id"], on="2026-02-02"
    )
    supplier = procurement.add_supplier(store, ACTOR, name="City Interpreters Ltd")
    contract = procurement.add_contract(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Framework",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    procurement.transition_contract(
        store, ACTOR, contract["id"], to_status="active", on="2026-01-01"
    )
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="March",
        amount_cents=50_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        contract_id=contract["id"],
    )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-03-01"
    )
    procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=20_000,
        received_on="2026-03-10",
        due_on="2026-04-09",
    )
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 46
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["staff_absences"] == 1
        assert counts["absence_handover_items"] == 1
        assert counts["correspondence_items"] == 1
        assert counts["policy_acknowledgements"] == 1
        assert counts["supplier_invoices"] == 1
    finally:
        fresh.close()


def test_v12_bundle_imports_with_empty_absence_policies_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 12
    for table in ROUND12_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in ROUND12_TABLES)
    finally:
        fresh.close()
