"""equality language CLI flow: equality, language, supervision, funder packs."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_equality_language_cli_flow(tmp_path, capsys):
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
            "Omar Haddad",
            "--language",
            "ar",
            "--household-size",
            "4",
            "--monthly-income-cents",
            "1800",
        )
        == 0
    )
    person = out(capsys)

    # Equality: consent profile, benchmark, suppressed report.
    assert (
        run(
            db,
            "equality-profile-set",
            "--person-id",
            str(person["id"]),
            "--consent-on",
            "2026-01-10",
            "--gender",
            "male",
            "--ethnicity",
            "arab",
        )
        == 0
    )
    profile = out(capsys)
    assert profile["ethnicity"] == "arab"
    assert (
        run(
            db,
            "equality-benchmark-set",
            "--dimension",
            "ethnicity",
            "--category",
            "arab",
            "--population-share-bp",
            "500",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-equality", "--small-cell-threshold", "5") == 0
    report = out(capsys)
    arab = [c for c in report["dimensions"]["ethnicity"]["categories"] if c["category"] == "arab"][
        0
    ]
    assert arab["suppressed"] is True
    assert run(db, "equality-profile-list") == 0
    assert "ethnicity" not in out(capsys)[0]
    assert (
        run(
            db,
            "equality-action-create",
            "--dimension",
            "ethnicity",
            "--category",
            "arab",
            "--title",
            "Arabic outreach",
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
            "equality-action-transition",
            str(action["id"]),
            "--status",
            "done",
            "--evidence",
            "materials published",
        )
        == 0
    )
    capsys.readouterr()

    # Language access: gap for Arabic, then provision closes it.
    assert (
        run(
            db,
            "language-plan-create",
            "--title",
            "2026 plan",
            "--period-start",
            "2026-01-01",
            "--period-end",
            "2026-12-31",
        )
        == 0
    )
    plan = out(capsys)
    assert (
        run(
            db,
            "language-provision-add",
            "--plan-id",
            str(plan["id"]),
            "--language",
            "ar",
            "--status",
            "gap",
        )
        == 0
    )
    provision = out(capsys)
    assert run(db, "language-plan-transition", str(plan["id"]), "--status", "active") == 0
    capsys.readouterr()
    assert run(db, "report-language", "--as-of", "2026-02-01") == 0
    language = out(capsys)
    assert [g["language"] for g in language["gaps"]] == ["ar"]
    assert (
        run(
            db,
            "language-provision-transition",
            str(provision["id"]),
            "--status",
            "in_place",
            "--provider",
            "City Interpreters",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "language-material-add",
            "--title",
            "Housing rights",
            "--language",
            "ar",
            "--status",
            "published",
            "--reviewed-on",
            "2026-01-15",
            "--review-due-on",
            "2027-01-15",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "language-request-log", "--language", "ar", "--requested-on", "2026-01-20") == 0
    request = out(capsys)
    assert (
        run(
            db,
            "language-request-transition",
            str(request["id"]),
            "--status",
            "fulfilled",
            "--on",
            "2026-01-22",
        )
        == 0
    )
    capsys.readouterr()

    # Supervision.
    assert (
        run(
            db,
            "supervision-arrangement-create",
            "--supervisee-staff-id",
            str(attorney["id"]),
            "--supervisor-staff-id",
            str(supervisor["id"]),
            "--starts-on",
            "2026-01-01",
        )
        == 0
    )
    arrangement = out(capsys)
    assert (
        run(
            db,
            "supervision-session-schedule",
            "--arrangement-id",
            str(arrangement["id"]),
            "--scheduled-on",
            "2026-01-15",
        )
        == 0
    )
    session = out(capsys)
    assert (
        run(
            db,
            "supervision-session-transition",
            str(session["id"]),
            "--status",
            "held",
            "--duration-minutes",
            "60",
            "--matters-reviewed",
            "3",
            "--wellbeing-discussed",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "supervision-action-add",
            "--session-id",
            str(session["id"]),
            "--title",
            "Review deadlines",
            "--due-on",
            "2026-01-31",
        )
        == 0
    )
    sup_action = out(capsys)
    assert (
        run(
            db,
            "supervision-action-transition",
            str(sup_action["id"]),
            "--status",
            "done",
            "--evidence",
            "reviewed",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-supervision", "--as-of", "2026-01-20") == 0
    supervision = out(capsys)
    assert supervision["sessions_held"] == 1
    assert supervision["compliance_bp"] == 10000

    # Funder pack end to end.
    assert run(db, "programme-add", "--name", "Housing", "--issue", "housing") == 0
    programme = out(capsys)
    assert (
        run(
            db,
            "grant-add",
            "--programme-id",
            str(programme["id"]),
            "--funder",
            "City Foundation",
            "--amount-cents",
            "10000",
            "--currency",
            "EGP",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-12-31",
        )
        == 0
    )
    grant = out(capsys)
    assert run(db, "grant-transition", str(grant["id"]), "--to", "awarded") == 0
    capsys.readouterr()
    assert run(db, "grant-transition", str(grant["id"]), "--to", "active") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "funder-pack-create",
            "--grant-id",
            str(grant["id"]),
            "--title",
            "Q1 report",
            "--period-start",
            "2026-01-01",
            "--period-end",
            "2026-03-31",
            "--due-on",
            "2026-04-15",
            "--prepared-by-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    pack = out(capsys)
    assert run(db, "funder-requirement-list", "--pack-id", str(pack["id"])) == 0
    for req in out(capsys):
        assert (
            run(
                db,
                "funder-requirement-transition",
                str(req["id"]),
                "--status",
                "ready",
                "--evidence-ref",
                "docs/x.pdf",
            )
            == 0
        )
        capsys.readouterr()
    assert run(db, "funder-figure-collect", str(pack["id"])) == 0
    capsys.readouterr()
    assert run(db, "funder-figure-list", "--pack-id", str(pack["id"])) == 0
    figure = out(capsys)[0]
    assert (
        run(
            db,
            "funder-figure-verify",
            str(figure["id"]),
            "--verified-by-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "funder-pack-transition", str(pack["id"]), "--status", "in_review") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "funder-pack-transition",
            str(pack["id"]),
            "--status",
            "submitted",
            "--submitted-ref",
            "CF-Q1",
            "--on",
            "2026-04-10",
        )
        == 0
    )
    submitted = out(capsys)
    assert submitted["submission_count"] == 1
    assert run(db, "funder-pack-render", str(pack["id"])) == 0
    assert "Q1 report" in out(capsys)["markdown"]
    assert run(db, "report-funder-packs", "--as-of", "2026-04-12") == 0
    assert out(capsys)["by_status"]["submitted"] == 1

    # Attention + health + metrics see equality language.
    assert (
        run(
            db,
            "report-attention",
            "--as-of",
            "2026-04-12",
            "--choices-file",
            "examples/workday/clinic-choices.json",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 44
    assert health["counts"]["funder_report_packs"] == 1
    assert health["active_supervision_arrangements"] == 1
