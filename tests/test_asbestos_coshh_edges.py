"""asbestos coshh edges: attention, health counts, metrics, CSV privacy."""

from conftest import CHOICES

from casebridge import (
    asbestos,
    attention,
    coshh,
    csv_import,
    donations,
    gift_aid,
    lost_property,
    observability,
)
from tests.conftest import ACTOR


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    asbestos.add_material(
        store, ACTOR, code="ASB-1", condition="damaged", location_detail="Boiler room"
    )
    chemical = coshh.add_chemical(store, ACTOR, code="CH-1", containers=1, expires_on="2020-01-01")
    coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=False,
        assessed_on="2020-06-01",
        action_detail="Dispose",
    )
    lost_property.add_item(
        store,
        ACTOR,
        reference="LP-1",
        found_by_staff_id=attorney,
        category="clothing",
        found_on="2020-01-01",
        retention_days=30,
        description_detail="Red coat",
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
    return store


def test_attention_surfaces_asbestos_coshh(clinic):
    store = _seed(clinic)
    report = attention.attention_report(store, as_of="2026-06-01", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("asbestos", "high") in areas
    assert ("coshh", "high") in areas
    assert ("lost_property", "low") in areas
    assert ("gift_aid", "low") in areas
    assert "Boiler room" not in str(report)
    assert "Red coat" not in str(report)


def test_health_and_metrics_counts(clinic):
    store = _seed(clinic)
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["asbestos_action_required"] == 1
    assert health["asbestos_damaged"] == 1
    assert health["chemicals_quarantined"] == 1
    assert health["chemicals_expired"] == 1
    assert health["lost_property_retention_passed"] == 1
    assert health["gift_aid_unclaimed_donations"] == 1
    metrics = observability.metrics_text(store)
    assert "casebridge_asbestos_action_required 1" in metrics
    assert "casebridge_gift_aid_unclaimed_donations 1" in metrics


def test_csv_registers_exclude_private_detail(clinic, tmp_path):
    store = _seed(clinic)
    claim = gift_aid.create_claim(
        store, ACTOR, reference="GA-1", period_start="2026-01-01", period_end="2026-01-31"
    )
    gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-02-01")
    gift_aid.reject_claim(store, ACTOR, claim["id"], rejection_detail="Secret reason")
    for table in ("asbestos_materials", "chemicals", "lost_property_items", "gift_aid_claims"):
        path = tmp_path / f"{table}.csv"
        csv_import.write_csv_export(store, table, path)
        text = path.read_text()
        assert "Boiler room" not in text
        assert "Red coat" not in text
        assert "Secret reason" not in text
