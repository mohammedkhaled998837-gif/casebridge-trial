"""education pathways CLI flow: education, pathways, journey, accreditation."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_education_pathways_cli_flow(tmp_path, capsys):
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
            "partner-add",
            "--organisation",
            "Housing Advice Co",
            "--issues",
            "housing",
            "--response-target-days",
            "7",
        )
        == 0
    )
    partner = out(capsys)

    # Education: module, session, registration, delivery, report.
    assert (
        run(
            db,
            "education-module-create",
            "--title",
            "Tenant rights",
            "--topic",
            "housing",
            "--learning-outcomes",
            "Know notice periods",
            "--review-due-on",
            "2027-01-01",
        )
        == 0
    )
    module = out(capsys)
    assert (
        run(
            db,
            "education-module-transition",
            str(module["id"]),
            "--status",
            "active",
            "--on",
            "2026-01-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "education-session-create",
            "--title",
            "Housing session",
            "--starts-at",
            "2026-02-01T10:00:00+00:00",
            "--ends-at",
            "2026-02-01T12:00:00+00:00",
            "--module-id",
            str(module["id"]),
            "--facilitator-staff-id",
            str(attorney["id"]),
            "--capacity",
            "10",
        )
        == 0
    )
    session = out(capsys)
    assert run(db, "education-session-transition", str(session["id"]), "--status", "confirmed") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "education-register",
            "--session-id",
            str(session["id"]),
            "--person-id",
            str(person["id"]),
            "--confidence-before",
            "2",
        )
        == 0
    )
    registration = out(capsys)
    assert (
        run(
            db,
            "education-registration-resolve",
            str(registration["id"]),
            "--status",
            "attended",
            "--confidence-after",
            "4",
            "--satisfaction",
            "5",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "education-session-transition",
            str(session["id"]),
            "--status",
            "delivered",
            "--on",
            "2026-02-01",
        )
        == 0
    )
    delivered = out(capsys)
    assert delivered["actual_attendance"] == 1
    assert run(db, "report-education", "--as-of", "2026-02-02") == 0
    assert out(capsys)["mean_confidence_gain"] == 2.0
    assert run(db, "education-module-list", "--status", "active") == 0
    capsys.readouterr()
    assert run(db, "education-session-list") == 0
    capsys.readouterr()
    assert run(db, "education-registration-list", "--session-id", str(session["id"])) == 0
    capsys.readouterr()

    # Pathways: create, steps, readiness, activate, use, report.
    assert (
        run(
            db,
            "pathway-create",
            "--name",
            "Housing route",
            "--issue-area",
            "housing",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--review-on",
            "2026-12-01",
        )
        == 0
    )
    pathway = out(capsys)
    assert (
        run(
            db,
            "pathway-step-add",
            "--pathway-id",
            str(pathway["id"]),
            "--title",
            "Triage",
            "--step-kind",
            "triage",
            "--expected-days",
            "2",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "pathway-step-add",
            "--pathway-id",
            str(pathway["id"]),
            "--title",
            "Refer",
            "--step-kind",
            "refer",
            "--partner-id",
            str(partner["id"]),
            "--expected-days",
            "5",
            "--handoff-method",
            "secure email",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "pathway-step-add",
            "--pathway-id",
            str(pathway["id"]),
            "--title",
            "Follow up",
            "--step-kind",
            "follow_up",
            "--expected-days",
            "14",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "pathway-readiness", str(pathway["id"])) == 0
    assert out(capsys)["ready"] is True
    assert (
        run(
            db, "pathway-transition", str(pathway["id"]), "--status", "active", "--on", "2026-01-01"
        )
        == 0
    )
    capsys.readouterr()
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
        )
        == 0
    )
    intake = out(capsys)
    assert (
        run(
            db,
            "pathway-use-start",
            "--pathway-id",
            str(pathway["id"]),
            "--intake-id",
            str(intake["id"]),
            "--started-on",
            "2026-01-06",
        )
        == 0
    )
    use = out(capsys)
    assert (
        run(
            db,
            "pathway-use-advance",
            str(use["id"]),
            "--to-position",
            "3",
            "--status",
            "completed",
            "--on",
            "2026-01-20",
            "--outcome",
            "accepted",
            "--deviation-reason",
            "urgent",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "pathway-list") == 0
    capsys.readouterr()
    assert run(db, "pathway-use-list") == 0
    capsys.readouterr()
    assert run(db, "report-pathways", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["completed"] == 1

    # Journey: map, touchpoint, pain point, reports.
    assert (
        run(
            db,
            "journey-map-create",
            "--name",
            "Housing journey",
            "--issue-area",
            "housing",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--seed-default-stages",
        )
        == 0
    )
    journey_map = out(capsys)
    assert (
        run(
            db,
            "journey-map-transition",
            str(journey_map["id"]),
            "--status",
            "active",
            "--on",
            "2026-01-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "journey-touchpoint-record",
            "--person-id",
            str(person["id"]),
            "--occurred-on",
            "2026-01-05",
            "--stage-name",
            "waiting",
            "--wait-days",
            "21",
            "--friction-score",
            "4",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "journey-person", str(person["id"])) == 0
    assert out(capsys)["total_wait_days"] == 21
    assert (
        run(
            db,
            "journey-pain-create",
            "--map-id",
            str(journey_map["id"]),
            "--title",
            "Waiting silence",
            "--severity",
            "high",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--due-on",
            "2026-03-01",
        )
        == 0
    )
    pain = out(capsys)
    assert (
        run(
            db,
            "journey-pain-transition",
            str(pain["id"]),
            "--status",
            "resolved",
            "--resolution",
            "Text updates",
            "--evidence",
            "March report",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "journey-map-show", str(journey_map["id"])) == 0
    capsys.readouterr()
    assert run(db, "journey-map-list") == 0
    capsys.readouterr()
    assert run(db, "journey-pain-list") == 0
    capsys.readouterr()
    assert run(db, "report-journey", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["touchpoints"] == 1

    # Accreditation: framework, seed, cycle, assess, verify, award.
    assert (
        run(db, "accreditation-framework-create", "--name", "Quality Standard", "--version", "2026")
        == 0
    )
    framework = out(capsys)
    assert run(db, "accreditation-criteria-seed", str(framework["id"])) == 0
    assert out(capsys)["created_count"] == 8
    assert (
        run(db, "accreditation-framework-transition", str(framework["id"]), "--status", "active")
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "accreditation-cycle-create",
            "--framework-id",
            str(framework["id"]),
            "--title",
            "2026 cycle",
            "--lead-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    cycle = out(capsys)
    assert (
        run(db, "accreditation-cycle-readiness", str(cycle["id"]), "--partial-credit-percent", "40")
        == 0
    )
    readiness = out(capsys)
    for assessment in readiness["assessments"]:
        assert (
            run(
                db,
                "accreditation-assess",
                str(assessment["id"]),
                "--result",
                "met",
                "--evidence-ref",
                "evidence.pdf",
                "--assessed-by-staff-id",
                str(attorney["id"]),
            )
            == 0
        )
        capsys.readouterr()
        assert (
            run(
                db,
                "accreditation-verify",
                str(assessment["id"]),
                "--verified-by-staff-id",
                str(supervisor["id"]),
            )
            == 0
        )
        capsys.readouterr()
    for status in ("self_assessment", "evidence_review", "submitted"):
        assert run(db, "accreditation-cycle-transition", str(cycle["id"]), "--status", status) == 0
        capsys.readouterr()
    assert (
        run(
            db,
            "accreditation-visit-schedule",
            "--cycle-id",
            str(cycle["id"]),
            "--visit-on",
            "2026-04-10",
        )
        == 0
    )
    visit = out(capsys)
    assert (
        run(
            db,
            "accreditation-visit-resolve",
            str(visit["id"]),
            "--status",
            "completed",
            "--outcome",
            "Met",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "accreditation-cycle-transition",
            str(cycle["id"]),
            "--status",
            "awarded",
            "--expires-on",
            "2029-04-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "awarded"
    assert run(db, "accreditation-framework-list") == 0
    capsys.readouterr()
    assert run(db, "accreditation-cycle-list") == 0
    capsys.readouterr()
    assert run(db, "accreditation-action-list") == 0
    capsys.readouterr()
    assert (
        run(db, "report-accreditation", "--as-of", "2026-05-01", "--partial-credit-percent", "40")
        == 0
    )
    assert out(capsys)["totals"]["awarded"] == 1

    # Health, metrics, attention and CSV exports cover education pathways.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 46
    assert health["counts"]["education_sessions"] == 1
    assert health["active_pathways"] == 1
    assert main(["--db", str(db), "--country", "United Kingdom", "metrics"]) == 0
    metrics = capsys.readouterr().out
    assert "casebridge_active_pathways 1" in metrics
    assert "casebridge_open_journey_pain_points 0" in metrics
    export_path = tmp_path / "pathways.csv"
    assert run(db, "csv-export", "pathways", str(export_path)) == 0
    capsys.readouterr()
    assert "Housing route" in export_path.read_text(encoding="utf-8")
