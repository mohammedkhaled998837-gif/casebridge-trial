import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_caseload_credentials_cli_flow(tmp_path, capsys):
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
            "en,es",
            "--capacity",
            "5",
        )
        == 0
    )
    staff = out(capsys)
    assert (
        run(db, "interpreter-add", "--name", "Marta Diaz", "--languages", "es", "--modes", "phone")
        == 0
    )
    interpreter = out(capsys)
    # Impact
    assert run(db, "outcome-add", "--title", "Stable housing", "--level", "long") == 0
    outcome = out(capsys)
    assert (
        run(
            db,
            "indicator-add",
            "--outcome-id",
            str(outcome["id"]),
            "--name",
            "Sustained",
            "--target-value",
            "80",
            "--baseline-value",
            "40",
        )
        == 0
    )
    indicator = out(capsys)
    assert (
        run(
            db,
            "indicator-measure",
            "--indicator-id",
            str(indicator["id"]),
            "--period-start",
            "2026-01-01",
            "--period-end",
            "2026-03-31",
            "--value",
            "70",
            "--sample-size",
            "90",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "evidence-add",
            "--outcome-id",
            str(outcome["id"]),
            "--title",
            "Follow-up survey",
            "--strength",
            "strong",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-impact") == 0
    assert out(capsys)["totals"]["measured_indicators"] == 1
    # Wellbeing / caseload
    assert (
        run(
            db,
            "wellbeing-checkin",
            "--staff-id",
            str(staff["id"]),
            "--energy",
            "3",
            "--workload",
            "4",
            "--support",
            "4",
            "--checked-on",
            "2026-02-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "caseload-load",
            "--priority-emergency-weight",
            "3",
            "--priority-high-weight",
            "2",
            "--priority-normal-weight",
            "1",
            "--priority-low-weight",
            "1",
        )
        == 0
    )
    assert out(capsys)[0]["staff_id"] == staff["id"]
    assert (
        run(
            db,
            "report-wellbeing",
            "--as-of",
            "2026-02-02",
            "--days",
            "28",
            "--choices-file",
            "examples/workday/clinic-choices.json",
            "--priority-emergency-weight",
            "3",
            "--priority-high-weight",
            "2",
            "--priority-normal-weight",
            "1",
            "--priority-low-weight",
            "1",
        )
        == 0
    )
    assert out(capsys)["suppressed"] is True
    assert (
        run(
            db,
            "caseload-review-start",
            "--reviewer-staff-id",
            str(staff["id"]),
            "--reviewed-on",
            "2026-02-02",
        )
        == 0
    )
    review = out(capsys)
    assert run(db, "caseload-propose", str(review["id"])) == 0
    assert out(capsys)["count"] == 0
    assert run(db, "caseload-review-complete", str(review["id"])) == 0
    capsys.readouterr()
    # Interpreter QA
    assert (
        run(
            db,
            "credential-add",
            "--interpreter-id",
            str(interpreter["id"]),
            "--issued-on",
            "2025-01-01",
            "--expires-on",
            "2027-01-01",
            "--verified-on",
            "2025-01-10",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "interpreter-review",
            "--interpreter-id",
            str(interpreter["id"]),
            "--accuracy",
            "5",
            "--terminology",
            "4",
            "--conduct",
            "5",
            "--reviewed-on",
            "2026-01-15",
        )
        == 0
    )
    assert out(capsys)["result"] == "pass"
    assert run(db, "interpreter-eligibility", str(interpreter["id"]), "--as-of", "2026-02-01") == 0
    assert out(capsys)["eligible"] is True
    assert (
        run(
            db,
            "report-interpreter-qa",
            "--as-of",
            "2026-02-01",
            "--choices-file",
            "examples/workday/clinic-choices.json",
        )
        == 0
    )
    assert out(capsys)["eligible_by_language"] == {"es": 1}
    # Partnerships
    assert (
        run(
            db,
            "partner-add",
            "--organisation",
            "Housing Alliance",
            "--issues",
            "housing",
            "--response-target-days",
            "7",
        )
        == 0
    )
    partner = out(capsys)
    assert (
        run(
            db,
            "mou-create",
            "--partner-id",
            str(partner["id"]),
            "--title",
            "Joint clinic",
            "--starts-on",
            "2026-02-01",
            "--ends-on",
            "2027-01-31",
        )
        == 0
    )
    mou = out(capsys)
    assert (
        run(
            db,
            "protocol-add",
            "--mou-id",
            str(mou["id"]),
            "--title",
            "Referral pathway",
            "--response-days",
            "3",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "mou-transition", str(mou["id"]), "--status", "signed", "--on", "2026-02-02") == 0
    )
    capsys.readouterr()
    assert (
        run(db, "mou-transition", str(mou["id"]), "--status", "active", "--on", "2026-02-03") == 0
    )
    capsys.readouterr()
    assert run(db, "report-partnerships", "--as-of", "2026-03-01") == 0
    assert out(capsys)["totals"]["active"] == 1
