"""outreach governance CLI tour: outreach, QA, safeguarding, governance."""

import json

from casebridge.cli import main


def run(db, capsys, *argv):
    code = main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )
    out = capsys.readouterr().out
    assert code == 0, (argv, out)
    return json.loads(out)


def test_outreach_governance_cli_tour(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    run(db, capsys, "init")
    attorney = run(
        db,
        capsys,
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
    supervisor = run(
        db,
        capsys,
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
    person = run(
        db,
        capsys,
        "person-add",
        "--name",
        "Sam Lee",
        "--language",
        "en",
        "--household-size",
        "2",
        "--monthly-income-cents",
        "1000",
    )
    intake = run(
        db,
        capsys,
        "intake-add",
        "--person-id",
        str(person["id"]),
        "--issue",
        "housing",
        "--summary",
        "Needs help",
        "--received-on",
        "2026-01-05",
    )
    run(
        db,
        capsys,
        "intake-screen",
        str(intake["id"]),
        "--screener-id",
        str(attorney["id"]),
        "--choices-file",
        "examples/workday/clinic-choices.json",
    )
    matter = run(
        db,
        capsys,
        "intake-accept",
        str(intake["id"]),
        "--title",
        "Sam matter",
        "--opened-on",
        "2026-01-06",
        "--lead-staff-id",
        str(attorney["id"]),
    )

    location = run(
        db,
        capsys,
        "outreach-location-add",
        "--name",
        "Riverside Hall",
        "--area",
        "North",
        "--capacity",
        "30",
        "--step-free",
    )
    visit = run(
        db,
        capsys,
        "outreach-visit-schedule",
        "--location-id",
        str(location["id"]),
        "--title",
        "Mobile clinic",
        "--starts-at",
        "2026-02-01T09:00:00+00:00",
        "--ends-at",
        "2026-02-01T12:00:00+00:00",
        "--max-visit-hours",
        "12",
        "--lead-staff-id",
        str(attorney["id"]),
        "--vehicle",
        "Van 1",
        "--expected-attendance",
        "15",
    )
    run(db, capsys, "outreach-visit-transition", str(visit["id"]), "--to", "confirmed")
    run(
        db,
        capsys,
        "outreach-visit-transition",
        str(visit["id"]),
        "--to",
        "completed",
        "--actual-attendance",
        "12",
        "--mileage-km",
        "18",
    )
    report = run(db, capsys, "report-outreach", "--as-of", "2026-02-02")
    assert report["visits_by_status"]["completed"] == 1

    review = run(
        db,
        capsys,
        "qa-review-schedule",
        "--matter-id",
        str(matter["id"]),
        "--reviewer-id",
        str(supervisor["id"]),
        "--scheduled-on",
        "2026-02-03",
    )
    for item in review["items"]:
        run(
            db,
            capsys,
            "qa-review-item",
            str(review["id"]),
            "--item",
            item["item_key"],
            "--result",
            "pass",
            "--on",
            "2026-02-03",
        )
    done = run(
        db,
        capsys,
        "qa-review-complete",
        str(review["id"]),
        "--overall",
        "good",
        "--completed-on",
        "2026-02-03",
    )
    assert done["status"] == "completed" and done["pass_rate"] == 1.0
    run(db, capsys, "qa-review-close", str(review["id"]))
    assert run(db, capsys, "report-qa", "--as-of", "2026-02-04")["pass_rate"] == 1.0

    incident = run(
        db,
        capsys,
        "safeguarding-log",
        "--as-staff-id",
        str(supervisor["id"]),
        "--category",
        "adult_at_risk",
        "--summary",
        "Concern at outreach",
        "--reported-on",
        "2026-02-01",
        "--severity",
        "high",
        "--due-on",
        "2026-02-05",
        "--location-id",
        str(location["id"]),
    )
    run(
        db,
        capsys,
        "safeguarding-transition",
        str(incident["id"]),
        "--as-staff-id",
        str(supervisor["id"]),
        "--to",
        "triaged",
        "--assigned-to",
        str(supervisor["id"]),
    )
    aggregate = run(db, capsys, "report-safeguarding", "--as-of", "2026-02-02")
    assert aggregate["open_by_severity"] == {"high": 1}
    assert "Concern" not in json.dumps(aggregate)

    chair = run(
        db,
        capsys,
        "board-member-add",
        "--name",
        "Pat Chair",
        "--role",
        "chair",
        "--appointed-on",
        "2025-01-01",
    )
    trustee = run(
        db, capsys, "board-member-add", "--name", "Uma Trustee", "--appointed-on", "2025-01-01"
    )
    meeting = run(
        db,
        capsys,
        "governance-meeting-schedule",
        "--title",
        "February board",
        "--starts-at",
        "2026-02-10T18:00:00+00:00",
        "--ends-at",
        "2026-02-10T20:00:00+00:00",
        "--quorum",
        "2",
    )
    for member in (chair, trustee):
        run(
            db,
            capsys,
            "governance-attendance",
            str(meeting["id"]),
            "--board-member-id",
            str(member["id"]),
        )
    run(
        db,
        capsys,
        "governance-meeting-transition",
        str(meeting["id"]),
        "--to",
        "held",
        "--minutes-status",
        "approved",
    )
    decision = run(
        db,
        capsys,
        "governance-decision-add",
        str(meeting["id"]),
        "--title",
        "Expand outreach",
        "--owner-staff-id",
        str(supervisor["id"]),
        "--due-on",
        "2026-03-01",
    )
    run(
        db,
        capsys,
        "governance-decision-implement",
        str(decision["id"]),
        "--implemented-on",
        "2026-02-20",
    )
    gov = run(db, capsys, "report-governance", "--as-of", "2026-02-21")
    assert gov["decisions_by_status"] == {"implemented": 1}
