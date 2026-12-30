import json

from casebridge.cli import main


def run(db, *argv):
    code = main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )
    assert code == 0, argv
    return code


def run_json(db, capsys, *argv):
    run(db, *argv)
    return json.loads(capsys.readouterr().out)


def test_sessions_referrals_cli_tour(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    run(db, "init")
    capsys.readouterr()
    staff = run_json(
        db,
        capsys,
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
    interp = run_json(
        db,
        capsys,
        "interpreter-add",
        "--name",
        "Marta Diaz",
        "--languages",
        "pt",
        "--modes",
        "in_person",
    )
    person = run_json(
        db,
        capsys,
        "person-add",
        "--name",
        "Ana Lima",
        "--language",
        "pt",
        "--household-size",
        "2",
        "--monthly-income-cents",
        "1500",
    )
    intake = run_json(
        db,
        capsys,
        "intake-add",
        "--person-id",
        str(person["id"]),
        "--issue",
        "housing",
        "--summary",
        "Notice",
        "--received-on",
        "2026-01-05",
    )
    run(
        db,
        "intake-screen",
        str(intake["id"]),
        "--screener-id",
        str(staff["id"]),
        "--choices-file",
        "examples/workday/clinic-choices.json",
    )
    capsys.readouterr()
    matter = run_json(
        db,
        capsys,
        "intake-accept",
        str(intake["id"]),
        "--title",
        "Lima",
        "--opened-on",
        "2026-01-06",
        "--lead-staff-id",
        str(staff["id"]),
    )
    template = run_json(
        db,
        capsys,
        "checklist-template-add",
        "--name",
        "Housing standard",
        "--issue",
        "housing",
        "--item",
        "Tenancy deposit records",
    )
    applied = run_json(
        db, capsys, "checklist-apply", str(template["id"]), "--matter-id", str(matter["id"])
    )
    assert applied["added_count"] == 1
    progress = run_json(db, capsys, "checklist-progress", str(matter["id"]))
    assert progress["required_total"] == 5
    session = run_json(
        db,
        capsys,
        "session-create",
        "--title",
        "Housing clinic",
        "--starts-at",
        "2026-02-02T09:00:00+00:00",
        "--ends-at",
        "2026-02-02T12:00:00+00:00",
        "--capacity",
        "5",
        "--max-session-hours",
        "8",
        "--issue",
        "housing",
        "--lead-staff-id",
        str(staff["id"]),
    )
    booking = run_json(
        db,
        capsys,
        "session-book",
        str(session["id"]),
        "--person-id",
        str(person["id"]),
        "--booked-on",
        "2026-01-20",
        "--matter-id",
        str(matter["id"]),
    )
    assert booking["interpreter_needed"] is True
    run(
        db,
        "session-assign-interpreter",
        str(session["id"]),
        "--interpreter-id",
        str(interp["id"]),
        "--language",
        "pt",
    )
    capsys.readouterr()
    shown = run_json(db, capsys, "session-show", str(session["id"]))
    assert shown["languages_needed"] == []
    partner = run_json(
        db,
        capsys,
        "partner-add",
        "--organisation",
        "Housing Alliance",
        "--issues",
        "housing",
        "--response-target-days",
        "7",
    )
    referral = run_json(
        db,
        capsys,
        "referral-add",
        "--partner-id",
        str(partner["id"]),
        "--reason",
        "Specialist",
        "--sent-on",
        "2026-01-10",
        "--matter-id",
        str(matter["id"]),
    )
    followup = run_json(
        db, capsys, "referral-followup-add", str(referral["id"]), "--due-on", "2026-01-17"
    )
    run(
        db,
        "referral-followup-complete",
        str(followup["id"]),
        "--completed-on",
        "2026-01-16",
        "--outcome",
        "Confirmed",
    )
    capsys.readouterr()
    partners = run_json(db, capsys, "report-partners", "--today", "2026-01-20")
    assert partners[0]["open_referrals"] == 1
    funder = run_json(db, capsys, "report-funder", "--small-cell-threshold", "1")
    assert funder["anonymised"] is True
    assert funder["intakes_total"] == 1
    sessions = run_json(db, capsys, "report-sessions")
    assert sessions[0]["booked"] == 1
