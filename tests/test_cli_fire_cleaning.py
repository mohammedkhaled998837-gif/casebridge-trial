"""fire cleaning CLI flow: fire, cleaning, helpdesk, PPE."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_fire_cleaning_cli_flow(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert run(db, "init") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "staff-add",
            "--name",
            "Ana Ruiz",
            "--role",
            "attorney",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    staff = str(out(capsys)["id"])

    # Fire: add, check fail then pass, drill, report.
    assert run(db, "fire-equipment-add", "--code", "EXT-1", "--service-due-on", "2027-01-01") == 0
    item = out(capsys)
    assert (
        run(
            db,
            "fire-check",
            str(item["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--checked-on",
            "2026-01-05",
            "--fault-detail",
            "pressure",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert (
        run(
            db,
            "fire-check",
            str(item["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--checked-on",
            "2026-01-06",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "fire-drill-record",
            "--conducted-by-staff-id",
            staff,
            "--held-on",
            "2026-01-06",
            "--evacuation-seconds",
            "120",
            "--participants",
            "5",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-fire", "--as-of", "2026-01-07") == 0
    assert out(capsys)["totals"]["ready"] == 1

    # Cleaning: schedule (2026-01-05 Monday), visit, outcome, issue, report.
    assert (
        run(
            db,
            "cleaning-schedule-add",
            "--code",
            "CLN-1",
            "--starts-on",
            "2026-01-05",
            "--weekday",
            "0",
        )
        == 0
    )
    schedule = out(capsys)
    assert (
        run(db, "cleaning-visit-schedule", str(schedule["id"]), "--scheduled-on", "2026-01-05") == 0
    )
    visit = out(capsys)
    assert (
        run(
            db,
            "cleaning-visit-outcome",
            str(visit["id"]),
            "--outcome",
            "completed",
            "--actual-minutes",
            "60",
            "--quality",
            "pass",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "cleaning-issue-report",
            "--reported-by-staff-id",
            staff,
            "--schedule-id",
            str(schedule["id"]),
            "--detail",
            "missed bins",
            "--severity",
            "high",
            "--reported-on",
            "2026-01-06",
        )
        == 0
    )
    issue = out(capsys)
    assert (
        run(
            db,
            "cleaning-issue-resolve",
            str(issue["id"]),
            "--resolved-by-staff-id",
            staff,
            "--resolution",
            "done",
            "--resolved-on",
            "2026-01-07",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-cleaning", "--as-of", "2026-01-08") == 0
    report = out(capsys)
    assert report["totals"]["completion_rate"] == 1.0
    assert report["totals"]["open_issues"] == 0

    # Helpdesk: add, assign, update, resolve, close, report.
    assert (
        run(
            db,
            "helpdesk-ticket-add",
            "--code",
            "HD-1",
            "--reported-by-staff-id",
            staff,
            "--subject",
            "laptop",
            "--category",
            "hardware",
            "--priority",
            "high",
            "--opened-on",
            "2026-01-05",
            "--due-on",
            "2026-01-09",
        )
        == 0
    )
    ticket = out(capsys)
    assert ticket["due_on"] == "2026-01-09"  # clinic-chosen, stored exactly
    assert run(db, "helpdesk-assign", str(ticket["id"]), "--assignee-staff-id", staff) == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "helpdesk-update",
            str(ticket["id"]),
            "--author-staff-id",
            staff,
            "--body",
            "looking",
            "--created-on",
            "2026-01-05",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "helpdesk-status",
            str(ticket["id"]),
            "--status",
            "resolved",
            "--resolution",
            "fixed",
            "--on",
            "2026-01-06",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "helpdesk-status", str(ticket["id"]), "--status", "closed", "--on", "2026-01-07")
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-helpdesk", "--as-of", "2026-01-08") == 0
    assert out(capsys)["totals"]["closed"] == 1

    # PPE: add, issue, return, restock, report.
    assert (
        run(db, "ppe-item-add", "--code", "GLV-M", "--stock-quantity", "10", "--reorder-level", "2")
        == 0
    )
    ppe_item = out(capsys)
    assert (
        run(
            db,
            "ppe-issue",
            str(ppe_item["id"]),
            "--staff-id",
            staff,
            "--quantity",
            "4",
            "--issued-on",
            "2026-01-05",
        )
        == 0
    )
    issue_row = out(capsys)
    assert issue_row["available_after"] == 6
    assert (
        run(
            db, "ppe-return", str(issue_row["id"]), "--quantity", "1", "--returned-on", "2026-01-06"
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "ppe-restock", str(ppe_item["id"]), "--quantity", "5") == 0
    capsys.readouterr()
    assert run(db, "report-ppe", "--as-of", "2026-01-07") == 0
    report = out(capsys)
    assert report["totals"]["outstanding_units"] == 3
    assert report["totals"]["available_units"] == 12
