"""Transfer of domain tables and v1 bundle compatibility."""

import copy

from conftest import ACTOR, make_matter
from test_waitlist import screened_intake

from casebridge import recurrence, transfer, waitlist
from casebridge.store import Store


def test_export_import_round_trip_includes_waitlist_and_rules(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    recurrence.create_rule(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="Monthly check",
        kind="follow_up",
        interval_days=30,
        anchor_on="2026-01-15",
        max_occurrences=3,
    )
    recurrence.generate_due(store, ACTOR, until="2026-03-31")
    intake = screened_intake(clinic, "Waiting Person")
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )

    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 50
    assert len(bundle["tables"]["deadline_rules"]) == 1
    assert len(bundle["tables"]["waitlist_entries"]) == 1
    assert len(bundle["tables"]["deadlines"]) == 3

    restored = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(restored, ACTOR, copy.deepcopy(bundle))
        assert result["counts"]["deadline_rules"] == 1
        assert result["counts"]["waitlist_entries"] == 1
        rules = recurrence.list_rules(restored)
        assert rules[0]["occurrences_created"] == 3
        assert rules[0]["occurrences"][1]["parent_deadline_id"] is not None
        entries = waitlist.list_waitlist(
            restored,
            as_of="2026-01-10",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
        assert entries[0]["person_name"] == "Waiting Person"
    finally:
        restored.close()


def test_v1_bundle_imports_with_defaults(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    from casebridge import matters

    matters.add_deadline(
        store, ACTOR, matter_id=matter["id"], title="Filing", kind="filing", due_on="2026-02-01"
    )
    bundle = transfer.export_bundle(store)
    # Downgrade to a v1 shape: drop domain tables and deadline columns.
    bundle["schema_version"] = 1
    bundle["tables"].pop("deadline_rules")
    bundle["tables"].pop("waitlist_entries")
    for row in bundle["tables"]["deadlines"]:
        for column in ("rule_id", "occurrence", "parent_deadline_id"):
            row.pop(column)

    restored = Store(tmp_path / "v1.db")
    try:
        result = transfer.import_bundle(restored, ACTOR, bundle)
        assert result["counts"]["deadlines"] == 1
        assert result["counts"]["deadline_rules"] == 0
        assert result["counts"]["waitlist_entries"] == 0
        row = restored.conn.execute("SELECT rule_id, occurrence FROM deadlines").fetchone()
        assert row["rule_id"] is None
        assert row["occurrence"] is None
    finally:
        restored.close()
