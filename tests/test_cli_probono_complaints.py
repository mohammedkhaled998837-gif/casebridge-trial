"""probono complaints CLI flow: pro bono, limitation diary, complaints, milestones."""

import json

import pytest

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_probono_complaints_cli_flow(tmp_path, capsys):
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
    person = out(capsys)
    assert (
        run(
            db,
            "intake-add",
            "--person-id",
            str(person["id"]),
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
    intake = out(capsys)
    assert (
        run(
            db,
            "intake-screen",
            str(intake["id"]),
            "--screener-id",
            str(attorney["id"]),
            "--choices-file",
            "examples/workday/clinic-choices.json",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "intake-accept",
            str(intake["id"]),
            "--title",
            "Lee housing",
            "--opened-on",
            "2026-01-06",
            "--lead-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    matter = out(capsys)

    # Pro bono: member, match, offer, accept, complete, report.
    assert (
        run(
            db,
            "probono-member-add",
            "--name",
            "Priya Shah",
            "--firm",
            "Shah LLP",
            "--issue-areas",
            "housing,family",
            "--languages",
            "en",
            "--capacity",
            "2",
        )
        == 0
    )
    member = out(capsys)
    assert run(db, "probono-match", "--matter-id", str(matter["id"])) == 0
    match = out(capsys)
    assert match["eligible_count"] == 1 and match["candidates"][0]["score"] == 85
    assert (
        run(
            db,
            "probono-offer",
            "--member-id",
            str(member["id"]),
            "--matter-id",
            str(matter["id"]),
            "--offered-on",
            "2026-01-10",
        )
        == 0
    )
    placement = out(capsys)
    assert (
        run(
            db,
            "probono-placement-resolve",
            str(placement["id"]),
            "--status",
            "accepted",
            "--on",
            "2026-01-12",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "probono-placement-resolve",
            str(placement["id"]),
            "--status",
            "completed",
            "--on",
            "2026-02-01",
            "--hours-minutes",
            "300",
        )
        == 0
    )
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        run(db, "report-probono", "--as-of", "2026-02-02")
    assert exc.value.code == 2
    capsys.readouterr()
    assert run(db, "report-probono", "--as-of", "2026-02-02", "--stale-offer-days", "10") == 0
    assert out(capsys)["totals"]["completed_hours_minutes"] == 300
    assert run(db, "probono-member-list") == 0
    assert out(capsys)[0]["acceptance_rate_pct"] == 100.0
    assert run(db, "probono-placement-list", "--status", "completed") == 0
    assert len(out(capsys)) == 1
    assert run(db, "probono-member-transition", str(member["id"]), "--status", "paused") == 0
    capsys.readouterr()

    # Limitation diary: add, acknowledge, supersede, resolve, report.
    assert (
        run(
            db,
            "limitation-add",
            "--matter-id",
            str(matter["id"]),
            "--label",
            "Key date on file",
            "--key-date",
            "2026-06-01",
            "--source-note",
            "File note",
            "--owner-staff-id",
            str(attorney["id"]),
            "--warning-days",
            "90,30,7",
        )
        == 0
    )
    entry = out(capsys)
    assert (
        run(
            db,
            "limitation-acknowledge",
            str(entry["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--on",
            "2026-05-28",
        )
        == 0
    )
    assert out(capsys)["last_acknowledged_on"] == "2026-05-28"
    assert (
        run(
            db,
            "limitation-supersede",
            str(entry["id"]),
            "--key-date",
            "2026-07-01",
            "--source-note",
            "Corrected from letter",
        )
        == 0
    )
    replacement = out(capsys)
    assert replacement["supersedes_id"] == entry["id"]
    assert run(db, "limitation-list", "--status", "open", "--as-of", "2026-06-15") == 0
    assert out(capsys)[0]["band"] == "warning"
    assert run(db, "report-limitation", "--as-of", "2026-06-15") == 0
    assert out(capsys)["totals"]["open"] == 1
    assert (
        run(
            db,
            "limitation-resolve",
            str(replacement["id"]),
            "--status",
            "actioned",
            "--close-note",
            "Step recorded",
            "--on",
            "2026-06-20",
        )
        == 0
    )
    capsys.readouterr()

    # Complaints: handler independence enforced over CLI too.
    assert (
        run(
            db,
            "complaint-add",
            "--summary",
            "No updates",
            "--received-on",
            "2026-01-10",
            "--ack-target-days",
            "3",
            "--response-target-days",
            "21",
            "--matter-id",
            str(matter["id"]),
            "--handler-staff-id",
            str(attorney["id"]),
        )
        == 1
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "complaint-add",
            "--summary",
            "No updates",
            "--received-on",
            "2026-01-10",
            "--ack-target-days",
            "3",
            "--response-target-days",
            "21",
            "--matter-id",
            str(matter["id"]),
            "--category",
            "delay",
        )
        == 0
    )
    complaint = out(capsys)
    assert (
        run(
            db,
            "complaint-assign",
            str(complaint["id"]),
            "--handler-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "complaint-transition",
            str(complaint["id"]),
            "--status",
            "acknowledged",
            "--on",
            "2026-01-13",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "complaint-action-add",
            "--complaint-id",
            str(complaint["id"]),
            "--title",
            "Weekly updates",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--due-on",
            "2026-02-01",
        )
        == 0
    )
    action = out(capsys)
    assert (
        run(
            db,
            "complaint-transition",
            str(complaint["id"]),
            "--status",
            "responded",
            "--on",
            "2026-01-30",
            "--response-summary",
            "Apologised",
            "--outcome",
            "partly_upheld",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "complaint-action-resolve",
            str(action["id"]),
            "--status",
            "done",
            "--evidence",
            "Template live",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "complaint-transition",
            str(complaint["id"]),
            "--status",
            "closed",
            "--on",
            "2026-02-02",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "complaint-list", "--status", "closed") == 0
    assert len(out(capsys)) == 1
    assert run(db, "report-complaints", "--as-of", "2026-02-03") == 0
    assert out(capsys)["totals"]["closed"] == 1

    # Milestones: programme/grant via existing commands, then lifecycle.
    assert run(db, "programme-add", "--name", "Housing programme", "--issue", "housing") == 0
    programme = out(capsys)
    assert (
        run(
            db,
            "grant-add",
            "--programme-id",
            str(programme["id"]),
            "--funder",
            "City Trust",
            "--amount-cents",
            "50000",
            "--currency",
            "EGP",
            "--ends-on",
            "2026-12-31",
        )
        == 0
    )
    grant = out(capsys)
    assert (
        run(
            db,
            "milestone-add",
            "--grant-id",
            str(grant["id"]),
            "--title",
            "Q1 report",
            "--kind",
            "report",
            "--due-on",
            "2026-04-15",
            "--weight",
            "2",
        )
        == 0
    )
    milestone = out(capsys)
    assert run(db, "milestone-start", str(milestone["id"])) == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "milestone-submit",
            str(milestone["id"]),
            "--evidence-ref",
            "report-q1.pdf",
            "--submitted-by-staff-id",
            str(attorney["id"]),
            "--on",
            "2026-04-10",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "milestone-verify",
            str(milestone["id"]),
            "--verified-by-staff-id",
            str(attorney["id"]),
        )
        == 1
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "milestone-verify",
            str(milestone["id"]),
            "--verified-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-04-12",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "milestone-add",
            "--grant-id",
            str(grant["id"]),
            "--title",
            "Dropped deliverable",
            "--due-on",
            "2026-05-01",
        )
        == 0
    )
    dropped = out(capsys)
    assert run(db, "milestone-waive", str(dropped["id"]), "--reason", "Funder agreed") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "milestone-add",
            "--grant-id",
            str(grant["id"]),
            "--title",
            "Late review",
            "--due-on",
            "2026-03-01",
        )
        == 0
    )
    late = out(capsys)
    assert run(db, "milestone-missed", str(late["id"]), "--as-of", "2026-03-05") == 0
    capsys.readouterr()
    assert run(db, "milestone-list", "--grant-id", str(grant["id"])) == 0
    assert len(out(capsys)) == 3
    assert (
        run(db, "milestone-progress", "--grant-id", str(grant["id"]), "--as-of", "2026-04-15") == 0
    )
    assert out(capsys)["completion_pct"] == 75.0
    assert run(db, "report-milestones", "--as-of", "2026-04-15") == 0
    assert out(capsys)["totals"]["verified"] == 1
