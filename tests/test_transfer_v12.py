"""Schema v12 export/import round trip and pre-v12 bundle import."""

from casebridge import (
    complaints,
    funding,
    grant_milestones,
    limitation,
    probono,
    programmes,
    transfer,
)
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter

ROUND11_TABLES = (
    "probono_members",
    "probono_placements",
    "limitation_entries",
    "limitation_acknowledgements",
    "complaints",
    "complaint_actions",
    "grant_milestones",
)


def test_v12_round_trip(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    member = probono.add_member(
        store, ACTOR, full_name="Priya Shah", issue_areas="housing", languages="en"
    )
    probono.offer_placement(store, ACTOR, member_id=member["id"], matter_id=matter["id"])
    entry = limitation.add_entry(
        store,
        ACTOR,
        matter_id=matter["id"],
        label="Key date",
        key_date="2026-06-01",
        warning_days="90,30,7",
    )
    limitation.acknowledge_entry(store, ACTOR, entry["id"], on="2026-05-01")
    limitation.supersede_entry(
        store, ACTOR, entry["id"], key_date="2026-07-01", source_note="Corrected"
    )
    complaint = complaints.add_complaint(
        store,
        ACTOR,
        summary="Delay",
        matter_id=matter["id"],
        ack_target_days=3,
        response_target_days=21,
    )
    complaints.add_action(store, ACTOR, complaint_id=complaint["id"], title="Fix updates")
    programme = programmes.add_programme(store, ACTOR, name="Housing programme")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Trust",
        amount_cents=100_000,
        currency="EGP",
    )
    first = grant_milestones.add_milestone(store, ACTOR, grant_id=grant["id"], title="One")
    grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Two", depends_on_id=first["id"]
    )
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 46
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert counts["probono_placements"] == 1
        assert counts["limitation_entries"] == 2
        assert counts["limitation_acknowledgements"] == 1
        assert counts["complaint_actions"] == 1
        assert counts["grant_milestones"] == 2
    finally:
        fresh.close()


def test_v11_bundle_imports_with_empty_probono_complaints_tables(clinic, tmp_path):
    store = clinic["store"]
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 11
    for table in ROUND11_TABLES:
        del bundle["tables"][table]
    fresh = Store(tmp_path / "fresh.db")
    try:
        counts = transfer.import_bundle(fresh, ACTOR, bundle)["counts"]
        assert all(counts[table] == 0 for table in ROUND11_TABLES)
    finally:
        fresh.close()
