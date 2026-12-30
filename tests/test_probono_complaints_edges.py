"""probono complaints edges: attention, CSV registers, health, closed-record guards."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    complaints,
    csv_import,
    funding,
    grant_milestones,
    limitation,
    matters,
    observability,
    probono,
    programmes,
)
from casebridge.errors import NotFoundError, RuleError
from tests.conftest import ACTOR, make_matter


def _seed(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    member = probono.add_member(
        store, ACTOR, full_name="Priya Shah", issue_areas="housing", capacity=1
    )
    probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on="2026-01-01"
    )
    limitation.add_entry(
        store,
        ACTOR,
        matter_id=matter["id"],
        label="Key date",
        key_date="2026-01-20",
        owner_staff_id=clinic["attorney"]["id"],
        warning_days="30,7",
    )
    complaints.add_complaint(
        store,
        ACTOR,
        summary="No updates",
        received_on="2025-12-01",
        matter_id=matter["id"],
        ack_target_days=3,
        response_target_days=21,
    )
    programme = programmes.add_programme(store, ACTOR, name="Housing programme")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Trust",
        amount_cents=100_000,
        currency="EGP",
    )
    grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Q1 report", due_on="2026-01-15"
    )
    return matter


def test_attention_surfaces_probono_complaints_items(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-02-01", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"probono", "limitation", "complaints", "milestones"} <= areas
    messages = " ".join(item["message"] for item in report["items"])
    assert "unanswered" in messages
    assert "has passed" in messages
    assert "response overdue" in messages
    assert "overdue since 2026-01-15" in messages


def test_health_counts_and_metrics_probono_complaints(clinic):
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 44
    assert health["counts"]["probono_members"] == 1
    assert health["counts"]["complaints"] == 1
    assert health["active_probono_members"] == 1
    assert health["open_limitation_entries"] == 1
    assert health["open_complaints"] == 1
    assert health["open_grant_milestones"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_open_complaints 1" in metrics
    assert "casebridge_open_limitation_entries 1" in metrics


def test_csv_registers_probono_complaints(clinic, tmp_path):
    _seed(clinic)
    for entity in (
        "probono_members",
        "probono_placements",
        "limitation_entries",
        "complaints",
        "complaint_actions",
        "grant_milestones",
    ):
        result = csv_import.write_csv_export(clinic["store"], entity, tmp_path / f"{entity}.csv")
        assert result["rows"] >= 0
    complaints_csv = (tmp_path / "complaints.csv").read_text(encoding="utf-8")
    assert "No updates" not in complaints_csv  # summaries never export
    assert "category" in complaints_csv.splitlines()[0]


def test_closed_matter_guards(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    member = probono.add_member(store, ACTOR, full_name="Priya Shah", issue_areas="housing")
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="Work finished",
        force_reason="checklist waived by supervisor",
    )
    with pytest.raises(RuleError):
        probono.offer_placement(store, ACTOR, member_id=member["id"], matter_id=matter["id"])
    with pytest.raises(RuleError):
        limitation.add_entry(
            store,
            ACTOR,
            matter_id=matter["id"],
            label="X",
            key_date="2026-06-01",
            warning_days="30,7",
        )


def test_unknown_ids_and_escalation_flow(clinic):
    store = clinic["store"]
    with pytest.raises(NotFoundError):
        probono.match_candidates(store, matter_id=999)
    with pytest.raises(NotFoundError):
        limitation.acknowledge_entry(store, ACTOR, 999)
    complaint = complaints.add_complaint(
        store,
        ACTOR,
        summary="Unhappy",
        received_on="2026-01-10",
        ack_target_days=3,
        response_target_days=21,
    )
    escalated = complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="escalated", on="2026-01-20"
    )
    assert escalated["status"] == "escalated"
    back = complaints.transition_complaint(
        store, ACTOR, complaint["id"], to_status="investigating", on="2026-01-22"
    )
    assert back["status"] == "investigating"
