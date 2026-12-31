"""Schema v25 export/import round trip and pre-v25 bundle import."""

from casebridge import asbestos, coshh, donations, gift_aid, lost_property, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND24_TABLES = (
    "asbestos_materials",
    "asbestos_inspections",
    "chemicals",
    "chemical_assessments",
    "chemical_stock_moves",
    "lost_property_items",
    "gift_aid_claims",
    "gift_aid_claim_items",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    material = asbestos.add_material(store, ACTOR, code="ASB-1", condition="fair")
    asbestos.record_inspection(
        store,
        ACTOR,
        material["id"],
        inspected_by_staff_id=attorney,
        condition_found="fair",
        inspected_on="2026-01-05",
    )
    chemical = coshh.add_chemical(store, ACTOR, code="CH-1", containers=2)
    coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=True,
        assessed_on="2026-01-05",
    )
    coshh.move_stock(
        store,
        ACTOR,
        chemical["id"],
        moved_by_staff_id=attorney,
        delta_containers=1,
        moved_on="2026-01-06",
        reason="Delivery",
    )
    lost_property.add_item(
        store,
        ACTOR,
        reference="LP-1",
        found_by_staff_id=attorney,
        category="clothing",
        found_on="2026-01-05",
    )
    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=10_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    gift_aid.create_claim(
        store, ACTOR, reference="GA-1", period_start="2026-01-01", period_end="2026-01-31"
    )


def test_v25_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND24_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND24_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert asbestos.asbestos_report(target, as_of="2026-01-06")["totals"]["materials"] == 1
        assert coshh.coshh_report(target, as_of="2026-01-06")["totals"]["containers"] == 3
        assert lost_property.lost_property_report(target)["totals"]["stored"] == 1
        assert gift_aid.gift_aid_report(target)["totals"]["claims"] == 1
    finally:
        target.close()


def test_v24_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 24
    for table in ROUND24_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v24.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert asbestos.asbestos_report(target)["totals"]["materials"] == 0
        assert gift_aid.gift_aid_report(target)["totals"]["claims"] == 0
    finally:
        target.close()
