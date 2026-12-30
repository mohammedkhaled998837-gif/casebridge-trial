import json
import os
import stat
from pathlib import Path

import pytest
from conftest import ACTOR, make_matter

from casebridge import transfer
from casebridge.cli import main
from casebridge.errors import RuleError, ValidationError
from casebridge.store import Store

REPO_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_NAMES = {
    "STATE.md",
    "TODO.md",
    "PLAN.md",
    "NOTES.md",
    "SCRATCH.md",
    ".env",
    "credentials.json",
}


def run_cli(db, *argv):
    return main(["--db", str(db), "--actor", "Ana Ruiz", *argv])


def test_cli_end_to_end_json_and_text(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert run_cli(db, "init") == 0
    assert (
        run_cli(
            db,
            "staff-add",
            "--name",
            "Ana Ruiz",
            "--role",
            "attorney",
            "--languages",
            "en,es",
            "--capacity",
            "20",
        )
        == 0
    )
    assert (
        run_cli(
            db,
            "person-add",
            "--name",
            "Sam Lee",
            "--language",
            "en",
            "--household-size",
            "3",
            "--monthly-income-cents",
            "2100",
        )
        == 0
    )
    assert (
        run_cli(
            db,
            "intake-add",
            "--person-id",
            "1",
            "--issue",
            "housing",
            "--summary",
            "Eviction notice",
            "--received-on",
            "2026-01-05",
            "--adverse",
            "Harbor Properties",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "--db",
                str(db),
                "--actor",
                "Ana Ruiz",
                "--json",
                "intake-screen",
                "1",
                "--screener-id",
                "1",
                "--choices-file",
                "examples/workday/clinic-choices.json",
            ]
        )
        == 0
    )
    screened = json.loads(capsys.readouterr().out)
    assert screened["conflict_status"] == "clear"
    assert screened["eligibility"] == "within"
    assert (
        run_cli(
            db,
            "intake-accept",
            "1",
            "--title",
            "Lee housing matter",
            "--opened-on",
            "2026-01-06",
            "--lead-staff-id",
            "1",
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "status=open" in out
    assert main(["--db", str(db), "--json", "report-summary", "--today", "2026-01-10"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["matters_by_status"] == {"open": 1}


def test_cli_exit_codes_distinguish_input_from_rules(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    run_cli(db, "init")
    # Missing actor on a mutation: unusable input, exit 2.
    assert (
        main(
            [
                "--db",
                str(db),
                "staff-add",
                "--name",
                "X",
                "--role",
                "attorney",
                "--languages",
                "en",
                "--capacity",
                "20",
            ]
        )
        == 2
    )
    assert "validation_error" in capsys.readouterr().err
    # Unknown record: negative answer, exit 1.
    assert run_cli(db, "intake-show", "99") == 1
    assert "not_found" in capsys.readouterr().err
    # Bad enum value: exit 2.
    assert (
        run_cli(
            db,
            "staff-add",
            "--name",
            "X",
            "--role",
            "judge",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 2
    )
    capsys.readouterr()


def test_database_file_is_owner_only(tmp_path):
    db = tmp_path / "clinic.db"
    store = Store(db)
    store.close()
    assert stat.S_IMODE(os.stat(db).st_mode) == 0o600


def test_export_import_round_trip(clinic, tmp_path):
    store = clinic["store"]
    make_matter(clinic, adverse=["Harbor Properties"])
    export_path = tmp_path / "export.json"
    result = transfer.write_export(store, export_path)
    assert result["counts"]["matters"] == 1
    assert stat.S_IMODE(os.stat(export_path).st_mode) == 0o600

    fresh = Store(tmp_path / "fresh.db")
    try:
        imported = transfer.import_bundle(fresh, ACTOR, transfer.read_import_file(export_path))
        assert imported["counts"]["persons"] == 1
        assert imported["counts"]["adverse_parties"] == 1
        rows = fresh.conn.execute("SELECT title FROM matters").fetchall()
        assert [r[0] for r in rows] == ["Sam Lee matter"]
        # Importing again into a non-empty database refuses, changing nothing.
        with pytest.raises(RuleError, match="empty database"):
            transfer.import_bundle(fresh, ACTOR, transfer.read_import_file(export_path))
    finally:
        fresh.close()


def test_import_rejects_unknown_fields_and_bad_json(clinic, tmp_path):
    bundle = transfer.export_bundle(clinic["store"])
    bundle["tables"]["staff"][0]["salary"] = 123
    fresh = Store(tmp_path / "fresh.db")
    try:
        with pytest.raises(ValidationError, match="unknown field"):
            transfer.import_bundle(fresh, ACTOR, bundle)
    finally:
        fresh.close()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="not valid JSON"):
        transfer.read_import_file(bad)


def test_audit_trail_records_mutations(clinic):
    from casebridge.helpers import list_audit

    make_matter(clinic)
    entries = list_audit(clinic["store"], entity="matters")
    assert entries[0]["action"] == "matter.open"
    assert entries[0]["actor"] == ACTOR
    intake_entries = list_audit(clinic["store"], entity="intakes")
    actions = {e["action"] for e in intake_entries}
    assert {"intake.add", "intake.screen", "intake.accept"} <= actions


def test_repository_hygiene_no_internal_notes():
    offenders = []
    for path in REPO_ROOT.rglob("*"):
        if any(part in {".git", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.is_file() and path.name in FORBIDDEN_NAMES:
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert offenders == []


def test_readme_quick_start_commands_exist_in_parser():
    from casebridge.cli import build_parser

    parser = build_parser()
    subparsers = next(action for action in parser._actions if action.dest == "command")
    commands = set(subparsers.choices)
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for command in (
        "init",
        "staff-add",
        "person-add",
        "intake-add",
        "intake-screen",
        "intake-accept",
        "report-summary",
    ):
        assert command in commands
        assert command in readme
