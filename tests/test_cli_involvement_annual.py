import json

import pytest

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_involvement_annual_cli_flow(tmp_path, capsys):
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
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    attorney = out(capsys)

    # Involvement panel
    assert (
        run(
            db,
            "panel-create",
            "--name",
            "Housing voices",
            "--focus",
            "housing",
            "--facilitator-staff-id",
            str(supervisor["id"]),
            "--starts-on",
            "2026-01-01",
        )
        == 0
    )
    panel = out(capsys)
    member_ids = []
    for name in ("Jo", "Kim", "Pat"):
        assert (
            run(
                db,
                "panel-member-add",
                "--panel-id",
                str(panel["id"]),
                "--display-name",
                name,
                "--consent",
            )
            == 0
        )
        member = out(capsys)
        assert (
            run(
                db,
                "panel-member-transition",
                str(member["id"]),
                "--status",
                "active",
                "--on",
                "2026-01-02",
            )
            == 0
        )
        capsys.readouterr()
        member_ids.append(member["id"])
    assert run(db, "panel-transition", str(panel["id"]), "--status", "active") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "panel-meeting-schedule",
            "--panel-id",
            str(panel["id"]),
            "--scheduled-on",
            "2026-02-01",
        )
        == 0
    )
    meeting = out(capsys)
    for member_id in member_ids[:2]:
        assert (
            run(
                db,
                "panel-attendance",
                "--meeting-id",
                str(meeting["id"]),
                "--member-id",
                str(member_id),
            )
            == 0
        )
        capsys.readouterr()
    assert run(db, "panel-meeting-transition", str(meeting["id"]), "--status", "held") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "panel-recommendation-add",
            "--panel-id",
            str(panel["id"]),
            "--meeting-id",
            str(meeting["id"]),
            "--title",
            "Evening sessions",
            "--proposed-on",
            "2026-02-01",
        )
        == 0
    )
    rec = out(capsys)
    assert (
        run(
            db,
            "panel-recommendation-transition",
            str(rec["id"]),
            "--status",
            "accepted",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--due-on",
            "2026-04-01",
            "--on",
            "2026-02-05",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "report-involvement", "--as-of", "2026-02-10", "--unanswered-target-days", "10")
        == 0
    )
    assert out(capsys)["totals"]["active_members"] == 3

    # Recruitment
    assert (
        run(
            db,
            "campaign-create",
            "--title",
            "Spring",
            "--target-recruits",
            "2",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-03-31",
        )
        == 0
    )
    campaign = out(capsys)
    assert run(db, "campaign-transition", str(campaign["id"]), "--status", "open") == 0
    capsys.readouterr()
    assert run(db, "volunteer-add", "--name", "Vera", "--applied-on", "2026-01-01") == 0
    volunteer = out(capsys)
    assert (
        run(
            db,
            "application-add",
            "--campaign-id",
            str(campaign["id"]),
            "--volunteer-id",
            str(volunteer["id"]),
            "--applied-on",
            "2026-01-05",
            "--source",
            "partner",
        )
        == 0
    )
    application = out(capsys)
    with pytest.raises(SystemExit) as missing:
        run(db, "report-recruitment", "--as-of", "2026-01-10")
    assert missing.value.code == 2
    assert "--stale-target-days" in capsys.readouterr().err
    assert run(db, "report-recruitment", "--as-of", "2026-01-10", "--stale-target-days", "10") == 0
    assert out(capsys)["funnel_by_stage"] == {"applied": 1}
    assert application["stage"] == "applied"

    # Records + annual
    assert run(db, "report-records", "--as-of", "2026-02-10") == 0
    assert out(capsys)["schedule_review"]["never_reviewed"] is True
    assert (
        run(
            db,
            "annual-create",
            "--year",
            "2026",
            "--summary",
            "Year summary.",
            "--prepared-by-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    report = out(capsys)
    assert run(db, "annual-collect-figures", str(report["id"])) == 0
    collected = out(capsys)
    figures = {f["key"]: f["value"] for f in collected["collected"]}
    assert figures["panel_meetings_held"] == 1
    assert figures["volunteers_applied"] == 1
    assert run(db, "annual-pack", str(report["id"])) == 0
    pack = out(capsys)
    assert pack["involvement_totals"]["active_members"] == 3
    assert run(db, "report-annual", "--as-of", "2026-06-01") == 0
    assert out(capsys)["unpublished"] == 1
