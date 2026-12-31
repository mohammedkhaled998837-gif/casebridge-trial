"""equality language integration edges: attention, health, metrics, CSV."""

from conftest import CHOICES, assert_private_file_mode

from casebridge import (
    attention,
    csv_import,
    equality,
    funder_packs,
    language_access,
    language_materials,
    observability,
    supervision,
)
from tests.conftest import ACTOR, make_person


def test_attention_surfaces_equality_language_items(clinic):
    store = clinic["store"]
    make_person(store, name="Omar", language="ar")
    equality.create_action(
        store, ACTOR, dimension="gender", title="Overdue action", due_on="2026-01-01"
    )
    plan = language_access.create_plan(
        store, ACTOR, title="Plan", period_start="2026-01-01", period_end="2026-12-31"
    )
    language_access.add_provision(store, ACTOR, plan_id=plan["id"], language="ar", status="gap")
    language_access.transition_plan(store, ACTOR, plan["id"], to_status="active")
    language_materials.log_request(store, ACTOR, language="ar", requested_on="2026-01-05")
    supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=clinic["attorney"]["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        cadence_days=30,
        starts_on="2026-01-01",
    )
    report = attention.attention_report(store, as_of="2026-03-01", choices=CHOICES)
    areas = {(item["area"], item["severity"]) for item in report["items"]}
    assert ("equality", "medium") in areas
    assert ("language", "high") in areas
    assert ("supervision", "high") in areas
    messages = " ".join(item["message"] for item in report["items"])
    assert "no language cover for ar" in messages
    assert "supervision overdue for Ana Ruiz" in messages


def test_health_and_metrics_equality_language(clinic):
    store = clinic["store"]
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["counts"]["equality_profiles"] == 0
    assert health["open_funder_packs"] == 0
    # Premises and volunteer overdue checks are separate counters.
    assert "overdue_premises_checks" in health
    assert "overdue_volunteer_checks" in health
    metrics = observability.metrics_text(store)
    assert "casebridge_open_language_requests 0" in metrics
    assert "casebridge_active_supervision_arrangements 0" in metrics
    assert 'casebridge_records{table="funder_report_packs"} 0' in metrics


def test_csv_equality_language_registers_and_no_equality_profiles(clinic, tmp_path):
    store = clinic["store"]
    equality.create_action(store, ACTOR, dimension="gender", title="Action")
    target = tmp_path / "actions.csv"
    result = csv_import.write_csv_export(store, "equality_actions", target)
    assert result["rows"] == 1
    assert_private_file_mode(target)
    for entity in (
        "language_provisions",
        "language_materials",
        "supervision_arrangements",
        "supervision_actions",
        "funder_packs",
        "funder_figures",
        "funder_queries",
    ):
        out = tmp_path / f"{entity}.csv"
        assert csv_import.write_csv_export(store, entity, out)["rows"] == 0
    # Equality characteristics never export as a register.
    from casebridge.csv_exports import EXPORT_QUERIES

    assert "equality_profiles" not in EXPORT_QUERIES
    assert funder_packs.PACK_STATUSES[0] == "draft"
