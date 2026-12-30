"""rota safety CLI flow: rota, onboarding, safety, backups."""

import json

import pytest

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_rota_safety_cli_flow(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert run(db, "init") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "staff-add",
            "--name",
            "Sue Park",
            "--role",
            "supervisor",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    supervisor = out(capsys)
    assert (
        run(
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
    attorney = out(capsys)
    assert (
        run(
            db,
            "staff-add",
            "--name",
            "Nia New",
            "--role",
            "paralegal",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    starter = out(capsys)

    # Rota: period, shifts, publish, swap, report.
    assert (
        run(
            db,
            "rota-period-add",
            "--code",
            "JAN26",
            "--title",
            "January duty",
            "--starts-on",
            "2026-01-05",
            "--max-period-days",
            "92",
            "--ends-on",
            "2026-01-06",
        )
        == 0
    )
    period = out(capsys)
    for day in ("2026-01-05", "2026-01-06"):
        assert (
            run(
                db,
                "rota-shift-add",
                "--period-id",
                str(period["id"]),
                "--staff-id",
                str(attorney["id"]),
                "--shift-date",
                day,
                "--start-minute",
                "540",
                "--end-minute",
                "1020",
                "--max-shift-minutes",
                "960",
            )
            == 0
        )
        shift = out(capsys)
    assert (
        run(
            db,
            "rota-period-transition",
            str(period["id"]),
            "--status",
            "published",
            "--on",
            "2026-01-02",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "rota-swap-request",
            "--shift-id",
            str(shift["id"]),
            "--to-staff-id",
            str(starter["id"]),
            "--reason",
            "court",
        )
        == 0
    )
    swap = out(capsys)
    assert (
        run(
            db,
            "rota-swap-decide",
            str(swap["id"]),
            "--decision",
            "approved",
            "--decided-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-01-03",
        )
        == 0
    )
    assert out(capsys)["shift"]["staff_id"] == starter["id"]
    assert run(db, "report-rota", "--as-of", "2026-01-05") == 0
    assert out(capsys)["totals"]["published"] == 1
    assert run(db, "rota-period-list", "--status", "published") == 0
    capsys.readouterr()
    assert run(db, "rota-shift-list", "--period-id", str(period["id"])) == 0
    assert len(out(capsys)) == 2

    # Onboarding: start, complete a task, review, report.
    assert (
        run(
            db,
            "onboarding-start",
            "--staff-id",
            str(starter["id"]),
            "--start-on",
            "2026-02-02",
            "--probation-ends-on",
            "2026-05-02",
            "--buddy-staff-id",
            str(attorney["id"]),
            "--manager-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    case = out(capsys)
    task = case["tasks"][0]
    assert (
        run(
            db,
            "onboarding-task-complete",
            str(task["id"]),
            "--completed-by-staff-id",
            str(starter["id"]),
            "--on",
            "2026-02-03",
            "--evidence-note",
            "filed",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "onboarding-review-schedule",
            "--case-id",
            str(case["id"]),
            "--kind",
            "day_30",
            "--due-on",
            "2026-03-04",
            "--reviewer-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    review = out(capsys)["reviews"][0]
    assert (
        run(
            db,
            "onboarding-review-complete",
            str(review["id"]),
            "--outcome",
            "on_track",
            "--held-on",
            "2026-03-04",
            "--summary",
            "settling in",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-onboarding", "--as-of", "2026-03-05") == 0
    assert out(capsys)["totals"]["open"] == 1
    assert run(db, "onboarding-list", "--status", "in_progress") == 0
    capsys.readouterr()

    # Safety: report, assign, action, close, report.
    assert (
        run(
            db,
            "safety-incident-report",
            "--reference",
            "HS-001",
            "--description",
            "Wet floor, no sign",
            "--occurred-on",
            "2026-01-10",
            "--reported-on",
            "2026-01-10",
            "--reported-by-staff-id",
            str(attorney["id"]),
            "--severity",
            "medium",
        )
        == 0
    )
    incident = out(capsys)
    assert (
        run(
            db,
            "safety-incident-assign",
            str(incident["id"]),
            "--investigator-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "safety-action-add",
            "--incident-id",
            str(incident["id"]),
            "--title",
            "Buy signs",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--due-on",
            "2026-01-17",
        )
        == 0
    )
    action = out(capsys)["actions"][0]
    assert (
        run(
            db,
            "safety-action-complete",
            str(action["id"]),
            "--on",
            "2026-01-15",
            "--completion-note",
            "done",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "safety-incident-transition",
            str(incident["id"]),
            "--status",
            "closed",
            "--on",
            "2026-01-16",
            "--closure-note",
            "signs in place",
        )
        == 0
    )
    assert out(capsys)["status"] == "closed"
    assert (
        run(
            db,
            "report-safety",
            "--as-of",
            "2026-01-20",
            "--critical-triage-days",
            "2",
            "--high-triage-days",
            "5",
            "--medium-triage-days",
            "9",
            "--low-triage-days",
            "20",
        )
        == 0
    )
    assert out(capsys)["totals"]["closed"] == 1
    assert run(db, "safety-incident-list", "--status", "closed") == 0
    capsys.readouterr()

    # Backups: system, job, run, restore test, report.
    assert (
        run(
            db,
            "it-system-add",
            "--name",
            "Case system",
            "--category",
            "case_management",
            "--owner-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    system = out(capsys)
    assert (
        run(
            db,
            "backup-job-add",
            "--system-id",
            str(system["id"]),
            "--code",
            "NIGHTLY",
            "--name",
            "Nightly backup",
            "--encrypted",
            "--owner-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    job = out(capsys)
    assert (
        run(
            db,
            "backup-run-record",
            "--job-id",
            str(job["id"]),
            "--started-on",
            "2026-01-10",
            "--size-bytes",
            "50000000",
            "--duration-minutes",
            "12",
        )
        == 0
    )
    backup_run = out(capsys)
    assert (
        run(
            db,
            "backup-restore-test",
            "--job-id",
            str(job["id"]),
            "--tested-on",
            "2026-01-11",
            "--tester-staff-id",
            str(attorney["id"]),
            "--run-id",
            str(backup_run["id"]),
            "--records-verified",
            "250",
        )
        == 0
    )
    assert out(capsys)["restore_test_due"] is False
    with pytest.raises(SystemExit) as missing:
        run(db, "report-backups", "--as-of", "2026-01-12")
    assert missing.value.code == 2
    assert "--stale-after-days" in capsys.readouterr().err
    assert run(db, "report-backups", "--as-of", "2026-01-12", "--stale-after-days", "5") == 0
    assert out(capsys)["totals"]["active"] == 1
    assert run(db, "backup-job-list", "--status", "active", "--as-of", "2026-01-12") == 0
    capsys.readouterr()
    assert run(db, "backup-run-list", "--job-id", str(job["id"])) == 0
    assert len(out(capsys)) == 1

    # Health and metrics carry rota safety counts.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 50
    assert health["published_rota_periods"] == 1
    assert health["open_onboarding_cases"] == 1
    assert health["active_backup_jobs"] == 1
    assert health["counts"]["safety_incidents"] == 1
