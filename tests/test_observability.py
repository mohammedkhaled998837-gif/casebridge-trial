"""Structured logging and health reporting."""

import json
import os

import pytest
from conftest import ACTOR, assert_private_file_mode, make_matter

from casebridge import observability
from casebridge.cli import main


def test_health_reports_ok_with_aggregate_counts(clinic):
    make_matter(clinic)
    result = observability.health(clinic["store"])
    assert result["status"] == "ok"
    assert result["integrity"] == "ok"
    assert result["schema_version"] == result["expected_schema_version"] == 50
    assert result["counts"]["matters"] == 1
    assert result["counts"]["persons"] == 1
    assert result["problems"] == []
    # No client-identifying data leaks into health output.
    assert "Sam Lee" not in json.dumps(result)


@pytest.mark.skipif(
    os.name != "posix",
    reason="chmod cannot make a file world-readable where POSIX "
    "permission bits do not exist (Windows uses ACLs)",
)
def test_health_flags_world_readable_database(clinic, tmp_path):
    path = clinic["store"].path
    os.chmod(path, 0o644)
    try:
        result = observability.health(clinic["store"])
        assert result["status"] == "degraded"
        assert any("0o600" in problem for problem in result["problems"])
    finally:
        os.chmod(path, 0o600)
    assert_private_file_mode(path)


def test_log_level_resolution(monkeypatch):
    monkeypatch.delenv("CASEBRIDGE_LOG_LEVEL", raising=False)
    assert observability.resolve_log_level() == "WARNING"
    assert observability.resolve_log_level("debug") == "DEBUG"
    assert observability.resolve_log_level("nonsense") == "WARNING"
    monkeypatch.setenv("CASEBRIDGE_LOG_LEVEL", "error")
    assert observability.resolve_log_level() == "ERROR"
    assert observability.resolve_log_level("INFO") == "INFO"  # flag beats env


def test_cli_health_and_status_commands(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    assert main(["--db", db, "--actor", ACTOR, "init"]) == 0
    capsys.readouterr()
    assert main(["--db", db, "--country", "United Kingdom", "--json", "health"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["counts"]["intakes"] == 0
    assert main(["--db", db, "--country", "United Kingdom", "--json", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    # Text health is for a person at the terminal: core status and
    # non-zero gauges only, not hundreds of zero gauge lines.
    assert main(["--db", db, "--country", "United Kingdom", "health"]) == 0
    text = capsys.readouterr().out
    assert "status=ok" in text
    assert "foreign_key_violations=0" in text
    assert "lifts_isolated=0" not in text
    assert len(text.splitlines()) < 30


def test_cli_info_logging_goes_to_stderr_as_json(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    assert (
        main(["--db", db, "--country", "United Kingdom", "--log-level", "INFO", "--json", "health"])
        == 0
    )
    captured = capsys.readouterr()
    json.loads(captured.out)  # stdout stays pure JSON
    lines = [line for line in captured.err.splitlines() if line.strip()]
    assert lines, "expected a structured log line on stderr"
    record = json.loads(lines[-1])
    assert record["event"] == "command.succeeded"
    assert record["level"] == "info"
    assert "ts" in record
    assert record["command"] == "health"
    assert "duration_ms" in record


def test_metrics_text_is_prometheus_format(clinic):
    make_matter(clinic)
    text = observability.metrics_text(clinic["store"])
    assert "casebridge_up 1" in text
    assert 'casebridge_records{table="matters"} 1' in text
    assert "casebridge_pending_deadlines 0" in text
    assert "Sam Lee" not in text


def test_cli_metrics_command(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    assert main(["--db", db, "--actor", ACTOR, "init"]) == 0
    capsys.readouterr()
    assert main(["--db", db, "--country", "United Kingdom", "metrics"]) == 0
    out = capsys.readouterr().out
    assert "# TYPE casebridge_up gauge" in out
    assert "casebridge_up 1" in out


def test_health_and_metrics_include_followups_and_sessions(clinic):
    from conftest import make_matter

    from casebridge import partners, scheduling, sessions

    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    referral = scheduling.add_referral(
        store,
        "coordinator",
        organisation="Alliance",
        reason="x",
        sent_on="2020-01-01",
        matter_id=matter["id"],
    )
    partners.add_followup(store, "coordinator", referral["id"], due_on="2020-01-08")
    sessions.create_session(
        store,
        "coordinator",
        title="Clinic",
        starts_at="2026-02-02T09:00:00+00:00",
        ends_at="2026-02-02T12:00:00+00:00",
        capacity=5,
        max_session_hours=8,
    )
    result = observability.health(store)
    assert result["pending_followups"] == 1
    assert result["overdue_followups"] == 1
    assert result["scheduled_sessions"] == 1
    assert result["counts"]["clinic_sessions"] == 1
    metrics = observability.metrics_text(store)
    assert "casebridge_overdue_followups 1" in metrics
    assert "casebridge_scheduled_sessions 1" in metrics


def test_health_derived_visitors_utilities_counts(clinic):
    store = clinic["store"]
    staff_id = clinic["attorney"]["id"]
    with store.write() as conn:
        conn.execute(
            "INSERT INTO franking_credits (topped_up_by_staff_id, topped_up_on,"
            " amount_cents, note, created_at, updated_at)"
            " VALUES (?, '2026-01-01', 1000, '', 't', 't')",
            (staff_id,),
        )
        conn.execute(
            "INSERT INTO mail_dispatches (code, kind, service, prepared_by_staff_id,"
            " postage_cents, tracking_ref, proof_ref, status, return_reason, note,"
            " created_at, updated_at) VALUES ('M1', 'letter', 'franked', ?, 250,"
            " '', '', 'sent', '', '', 't', 't')",
            (staff_id,),
        )
        conn.execute(
            "INSERT INTO first_aid_equipment (code, kind, location_detail, status,"
            " check_interval_days, restock_required, note, created_at, updated_at)"
            " VALUES ('FA1', 'kit', 'hall', 'in_service', 30, 0, '', 't', 't')"
        )
        conn.execute(
            "INSERT INTO first_aid_equipment (code, kind, location_detail, status,"
            " check_interval_days, restock_required, note, created_at, updated_at)"
            " VALUES ('FA2', 'kit', 'hall', 'in_service', 30, 1, '', 't', 't')"
        )
    result = observability.health(store)
    assert result["franking_balance_cents"] == 750
    assert result["first_aid_ready"] == 1


def test_health_library_available_copies_subtracts_loans(clinic):
    store = clinic["store"]
    with store.write() as conn:
        cur = conn.execute(
            "INSERT INTO library_items (code, title, kind, copies_total, loan_days,"
            " status, shelf_detail, note, created_at, updated_at)"
            " VALUES ('L1', 'Guide', 'book', 3, 14, 'active', '', '', 't', 't')"
        )
        conn.execute(
            "INSERT INTO library_loans (item_id, staff_id, loaned_on, due_on,"
            " condition, status, note, created_at, updated_at)"
            " VALUES (?, ?, '2026-01-01', '2999-01-01', 'good', 'outstanding',"
            " '', 't', 't')",
            (cur.lastrowid, clinic["attorney"]["id"]),
        )
    result = observability.health(store)
    assert result["library_outstanding_loans"] == 1
    assert result["library_available_copies"] == 2


def test_health_key_set_and_order_snapshot(clinic):
    # Guards dedup conversions: a dropped or reordered health count
    # changes this digest. Update only with a deliberate key change.
    import hashlib

    result = observability.health(clinic["store"])
    keys = list(result)
    # Invented-target counters removed (safety triage, petty stale);
    # never-reconciled/never-succeeded facts counted instead: net -1.
    # database_permissions joined deliberately: health states where
    # file access comes from (0o600 on POSIX, the user account on
    # Windows) instead of only degrading. Net +1 since the snapshot.
    assert "database_permissions" in result
    # In its place in the expected list: after database_mode,
    # before log_level, as the tenth key.
    assert keys[8:11] == ["database_mode", "database_permissions", "log_level"]
    assert len(keys) == 410
    # Emergency-light overdue counter removed: it judged by an
    # invented 30-day interval; never-tested stays as a fact.
    assert "emergency_lights_test_overdue" not in result
    assert "emergency_lights_never_tested" in result
    # Travel waiting counts stay as facts; overdue needs a clinic target.
    assert "travel_claims_awaiting_decision" in result
    assert "travel_claims_awaiting_payment" in result
    assert keys[:3] == ["status", "version", "schema_version"]
    assert keys[-1] == "problems"
    digest = hashlib.sha256("\n".join(keys).encode()).hexdigest()
    assert digest == "e19ece268739891093c85ed3a41c9af392475ec29186957fd3c2a8b0cd2d27be"


def test_health_without_setup_says_not_set_up_yet(tmp_path, capsys):
    """First command on a fresh install: no country chosen yet.

    Health must not assume a default country, and must not fail
    with the sourced-settings refusal. It says setup has not been
    done, names the first step, and returns the documented
    setup_required code with exit 2.
    """
    db = str(tmp_path / "clinic.db")
    assert main(["--db", db, "--json", "health"]) == 2
    captured = capsys.readouterr()
    payload = json.loads(captured.err.strip().splitlines()[-1])
    assert payload["error"] == "setup_required"
    assert "not set up yet" in payload["message"]
    assert "--country" in payload["message"]
    assert "country must name" not in payload["message"]
    # Naming the country (the setup step) makes health answer.
    assert main(["--db", db, "--country", "United Kingdom", "--json", "health"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
