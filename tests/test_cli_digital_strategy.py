import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "coordinator", "--country", "United Kingdom", "--json", *argv]
    )


def test_digital_strategy_cli_flow(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    assert run(db, "init") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "plan-create",
            "--title",
            "Plan",
            "--period-start",
            "2027-01-01",
            "--period-end",
            "2029-12-31",
        )
        == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert run(db, "objective-add", "--plan-id", str(plan["id"]), "--title", "Access") == 0
    objective = json.loads(capsys.readouterr().out)
    assert run(db, "plan-transition", str(plan["id"]), "--status", "active") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "kpi-add",
            "--name",
            "Sessions",
            "--target-value",
            "50",
            "--objective-id",
            str(objective["id"]),
        )
        == 0
    )
    kpi = json.loads(capsys.readouterr().out)
    assert (
        run(
            db,
            "kpi-measure",
            "--kpi-id",
            str(kpi["id"]),
            "--period-start",
            "2027-01-01",
            "--period-end",
            "2027-03-31",
            "--value",
            "40",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-strategy") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["kpis"][0]["attainment_pct"] == 80.0

    assert (
        run(
            db,
            "risk-add",
            "--title",
            "Lease",
            "--likelihood",
            "3",
            "--impact",
            "4",
            "--review-on",
            "2026-01-01",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-risks", "--as-of", "2026-06-01") == 0
    assert len(json.loads(capsys.readouterr().out)["overdue_reviews"]) == 1

    assert run(db, "premises-add", "--name", "Hub", "--monthly-cost-cents", "900") == 0
    site = json.loads(capsys.readouterr().out)
    assert (
        run(
            db,
            "digital-session-schedule",
            "--title",
            "Email",
            "--starts-at",
            "2027-01-10T10:00+00:00",
            "--ends-at",
            "2027-01-10T12:00+00:00",
            "--premises-id",
            str(site["id"]),
        )
        == 0
    )
    session = json.loads(capsys.readouterr().out)
    assert (
        run(
            db,
            "digital-book",
            "--session-id",
            str(session["id"]),
            "--display-name",
            "Walk-in",
            "--skill-before",
            "2",
        )
        == 0
    )
    attendee = json.loads(capsys.readouterr().out)
    assert run(db, "digital-attendance", str(attendee["id"]), "--skill-after", "4") == 0
    capsys.readouterr()
    assert run(db, "digital-session-transition", str(session["id"]), "--status", "held") == 0
    capsys.readouterr()
    assert run(db, "report-digital") == 0
    assert json.loads(capsys.readouterr().out)["mean_skill_gain"] == 2.0
    assert run(db, "report-facilities") == 0
    assert json.loads(capsys.readouterr().out)["monthly_cost_cents"] == 90000
