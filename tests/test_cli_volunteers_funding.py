"""volunteers funding CLI tour: volunteers, funding, feedback, retention."""

import json

from casebridge.cli import main


def run(db, *argv):
    code = main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )
    assert code == 0, argv
    return code


def run_json(db, capsys, *argv):
    run(db, *argv)
    return json.loads(capsys.readouterr().out)


def test_volunteers_funding_cli_tour(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    run(db, "init")
    capsys.readouterr()
    supervisor = run_json(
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
    programme = run_json(
        db, capsys, "programme-add", "--name", "Housing Clinic", "--issue", "housing"
    )
    grant = run_json(
        db,
        capsys,
        "grant-add",
        "--programme-id",
        str(programme["id"]),
        "--funder",
        "City Foundation",
        "--amount-cents",
        "1000",
        "--currency",
        "EGP",
        "--starts-on",
        "2026-01-01",
        "--ends-on",
        "2026-12-31",
    )
    run(db, "grant-transition", str(grant["id"]), "--to", "awarded")
    capsys.readouterr()
    run(db, "grant-transition", str(grant["id"]), "--to", "active")
    capsys.readouterr()
    run(db, "grant-budget", str(grant["id"]), "--category", "staffing", "--allocated-cents", "600")
    capsys.readouterr()
    run(
        db,
        "grant-expense",
        str(grant["id"]),
        "--category",
        "staffing",
        "--amount-cents",
        "100",
        "--spent-on",
        "2026-02-01",
        "--description",
        "payroll",
        "--approved-by",
        str(supervisor["id"]),
    )
    capsys.readouterr()
    shown = run_json(db, capsys, "grant-show", str(grant["id"]), "--as-of", "2026-03-01")
    assert shown["spent_cents"] == 10000
    funding = run_json(
        db,
        capsys,
        "report-funding",
        "--as-of",
        "2026-03-01",
        "--overspend-margin-percent",
        "10",
        "--ending-within-days",
        "30",
    )
    assert funding["programmes"][0]["remaining_cents"] == 90000

    volunteer = run_json(
        db,
        capsys,
        "volunteer-add",
        "--name",
        "Vera Vol",
        "--applied-on",
        "2026-01-02",
        "--languages",
        "en,es",
        "--skills",
        "housing",
    )
    for kind in ("induction", "safeguarding", "confidentiality"):
        run(
            db,
            "volunteer-training-record",
            str(volunteer["id"]),
            "--kind",
            kind,
            "--course",
            kind,
            "--completed-on",
            "2026-01-10",
            "--valid-months",
            "24",
        )
        capsys.readouterr()
    run(db, "volunteer-transition", str(volunteer["id"]), "--to", "screening", "--on", "2026-01-11")
    capsys.readouterr()
    run(db, "volunteer-transition", str(volunteer["id"]), "--to", "training", "--on", "2026-01-11")
    capsys.readouterr()
    active = run_json(
        db,
        capsys,
        "volunteer-transition",
        str(volunteer["id"]),
        "--to",
        "active",
        "--on",
        "2026-01-12",
        "--supervisor-id",
        str(supervisor["id"]),
    )
    assert active["status"] == "active"
    run(
        db,
        "volunteer-supervision-add",
        str(volunteer["id"]),
        "--supervisor-id",
        str(supervisor["id"]),
        "--held-on",
        "2026-02-01",
        "--interval-days",
        "90",
    )
    capsys.readouterr()
    run(
        db,
        "volunteer-hours-log",
        str(volunteer["id"]),
        "--worked-on",
        "2026-02-03",
        "--minutes",
        "180",
        "--activity",
        "intake desk",
        "--programme-id",
        str(programme["id"]),
    )
    capsys.readouterr()
    report = run_json(db, capsys, "report-volunteers", "--as-of", "2026-02-15")
    assert report["active_volunteers"] == 1
    assert report["hours_in_period"] == 3.0

    survey = run_json(
        db,
        capsys,
        "survey-create",
        "--title",
        "Spring satisfaction",
        "--programme-id",
        str(programme["id"]),
        "--opens-on",
        "2026-03-01",
        "--closes-on",
        "2026-03-31",
        "--response-target",
        "10",
    )
    run(db, "survey-transition", str(survey["id"]), "--to", "open", "--on", "2026-03-01")
    capsys.readouterr()
    form_code = "form-1"
    run(
        db,
        "feedback-add",
        str(survey["id"]),
        "--submitted-on",
        "2026-03-05",
        "--overall",
        "5",
        "--access",
        "4",
        "--recommend",
        "yes",
        "--token",
        form_code,
    )
    capsys.readouterr()
    feedback = run_json(
        db, capsys, "report-feedback", str(survey["id"]), "--small-cell-threshold", "5"
    )
    assert feedback["responses"] == 1
    assert feedback["overall_average"] == 5.0

    seeded = run_json(db, capsys, "retention-policy-seed")
    assert seeded["count"] == 4
    generated = run_json(db, capsys, "retention-generate")
    assert generated["created"] == 0  # nothing terminal yet
    retention = run_json(
        db, capsys, "report-retention", "--as-of", "2026-03-15", "--within-days", "90"
    )
    assert retention["by_status"] == {}
    assert len(retention["policies"]) == 4


def test_volunteers_funding_cli_error_exit_codes(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    run(db, "init")
    capsys.readouterr()
    code = main(
        [
            "--db",
            str(db),
            "--actor",
            "coordinator",
            "--country",
            "United Kingdom",
            "--json",
            "volunteer-show",
            "999",
        ]
    )
    assert code == 1
    capsys.readouterr()
    code = main(
        [
            "--db",
            str(db),
            "--actor",
            "coordinator",
            "--json",
            "grant-add",
            "--programme-id",
            "1",
            "--funder",
            "X",
            "--amount-cents",
            "-5",
        ]
    )
    assert code == 2
