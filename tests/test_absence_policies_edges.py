"""absence policies edges: attention, CSV registers, health, unknown ids."""

import pytest
from conftest import CHOICES

from casebridge import (
    absence,
    attention,
    correspondence,
    csv_import,
    observability,
    policies,
    procurement,
    procurement_orders,
)
from casebridge.errors import NotFoundError
from tests.conftest import ACTOR, make_matter


def _seed(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    entry = absence.request_absence(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        kind="sick",
        starts_on="2026-02-01",
        ends_on="2026-02-03",
    )
    absence.decide_absence(
        store,
        ACTOR,
        entry["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_required_days=5,
    )
    absence.add_handover_item(
        store, ACTOR, absence_id=entry["id"], title="Diary check", due_on="2026-02-01"
    )
    correspondence.add_item(
        store,
        ACTOR,
        direction="inbound",
        counterparty="Secret Agency",
        subject="Sensitive subject",
        item_on="2026-01-20",
        matter_id=matter["id"],
        response_due_on="2026-01-27",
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
        effective_on="2025-02-01",
        review_due_on="2026-01-15",
        on="2025-01-20",
    )
    supplier = procurement.add_supplier(store, ACTOR, name="City Interpreters Ltd")
    contract = procurement.add_contract(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Framework",
        starts_on="2025-03-01",
        ends_on="2026-02-28",
        notice_days=60,
        auto_renew=True,
    )
    procurement.transition_contract(
        store, ACTOR, contract["id"], to_status="active", on="2025-03-01"
    )
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Interpreting",
        amount_cents=10_000,
        requested_by_staff_id=clinic["attorney"]["id"],
    )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-01-05"
    )
    procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=10_000,
        received_on="2026-01-06",
        due_on="2026-01-20",
    )
    return matter


def test_attention_surfaces_absence_policies_items(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-02-02", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"absence", "correspondence", "policies", "procurement"} <= areas
    messages = " ".join(item["message"] for item in report["items"])
    assert "no named cover" in messages
    assert "response overdue" in messages
    assert "review overdue" in messages
    assert "notice deadline" in messages


def test_health_counts_and_metrics_absence_policies(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 50
    assert health["counts"]["staff_absences"] == 1
    assert health["counts"]["correspondence_items"] == 1
    assert health["counts"]["policies"] == 1
    assert health["counts"]["suppliers"] == 1
    assert health["open_correspondence_items"] == 1
    assert health["active_policies"] == 1
    assert health["active_suppliers"] == 1
    assert health["unpaid_supplier_invoices"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_open_correspondence_items 1" in metrics
    assert "casebridge_active_policies 1" in metrics
    assert "casebridge_unpaid_supplier_invoices 1" in metrics


def test_csv_registers_absence_policies(clinic, tmp_path):
    _seed(clinic)
    for entity in (
        "staff_absences",
        "handover_items",
        "correspondence_items",
        "policies",
        "policy_acknowledgements",
        "suppliers",
        "supplier_contracts",
        "purchase_orders",
        "supplier_invoices",
    ):
        result = csv_import.write_csv_export(clinic["store"], entity, tmp_path / f"{entity}.csv")
        assert result["rows"] >= 0
    corr_csv = (tmp_path / "correspondence_items.csv").read_text(encoding="utf-8")
    assert "Sensitive subject" not in corr_csv  # subjects never export
    assert "Secret Agency" not in corr_csv
    absence_csv = (tmp_path / "staff_absences.csv").read_text(encoding="utf-8")
    assert "sick" not in absence_csv  # absence kind never exports


def test_unknown_ids(clinic):
    store = clinic["store"]
    with pytest.raises(NotFoundError):
        absence.decide_absence(
            store,
            ACTOR,
            999,
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
            cover_required_days=5,
        )
    with pytest.raises(NotFoundError):
        correspondence.assign_item(store, ACTOR, 999, assigned_staff_id=clinic["attorney"]["id"])
    with pytest.raises(NotFoundError):
        policies.acknowledge_policy(store, ACTOR, 999, staff_id=clinic["attorney"]["id"])
    with pytest.raises(NotFoundError):
        procurement_orders.add_invoice(
            store, ACTOR, purchase_order_id=999, invoice_ref="X", amount_cents=100
        )
