"""water access CLI flow: water, emergency lighting, DSE, access."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_water_access_cli_flow(tmp_path, capsys):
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
    supervisor = str(out(capsys)["id"])

    # Water: add, fail, pass, list, report.
    assert run(db, "water-outlet-add", "--code", "WT-1", "--kind", "hot_tap") == 0
    outlet = out(capsys)
    assert (
        run(
            db,
            "water-check",
            str(outlet["id"]),
            "--checked-by-staff-id",
            staff,
            "--flushed-minutes",
            "3",
            "--minimum-flush-minutes",
            "2",
            "--temperature-tenths",
            "450",
            "--checked-on",
            "2026-01-05",
            "--action-detail",
            "raised thermostat",
        )
        == 0
    )
    assert out(capsys)["verdict"] == "fail"
    assert (
        run(
            db,
            "water-check",
            str(outlet["id"]),
            "--checked-by-staff-id",
            staff,
            "--flushed-minutes",
            "3",
            "--minimum-flush-minutes",
            "2",
            "--temperature-tenths",
            "560",
            "--checked-on",
            "2026-01-06",
        )
        == 0
    )
    assert out(capsys)["outlet_status"] == "in_service"
    assert run(db, "water-list", "--as-of", "2026-01-07") == 0
    assert out(capsys)[0]["next_flush_due_on"] == "2026-01-13"
    assert run(db, "water-check-list", str(outlet["id"])) == 0
    assert len(out(capsys)) == 2
    assert run(db, "report-water", "--as-of", "2026-01-20") == 0
    assert out(capsys)["totals"]["flush_overdue"] == 1

    # Emergency lighting: duration test derived from rated minutes.
    assert (
        run(
            db,
            "emergency-light-add",
            "--code",
            "EL-1",
            "--kind",
            "exit_sign",
            "--rated-duration-minutes",
            "180",
        )
        == 0
    )
    light = out(capsys)
    assert (
        run(
            db,
            "emergency-light-test",
            str(light["id"]),
            "--tested-by-staff-id",
            staff,
            "--test-kind",
            "duration",
            "--duration-minutes",
            "190",
            "--tested-on",
            "2026-01-05",
        )
        == 0
    )
    assert out(capsys)["outcome"] == "pass"
    assert (
        run(db, "emergency-light-list", "--test-interval-days", "30", "--as-of", "2026-01-20") == 0
    )
    assert out(capsys)[0]["next_test_due_on"] == "2026-02-04"
    assert run(db, "emergency-light-test-list", str(light["id"])) == 0
    assert len(out(capsys)) == 1
    assert (
        run(db, "report-emergency-lighting", "--test-interval-days", "30", "--as-of", "2026-02-10")
        == 0
    )
    assert out(capsys)["totals"]["test_overdue"] == 1

    # DSE: assessment, action, complete, report.
    assert (
        run(
            db,
            "dse-assessment-add",
            "--staff-id",
            staff,
            "--assessed-by-staff-id",
            supervisor,
            "--assessed-on",
            "2026-01-05",
            "--review-interval-days",
            "365",
            "--outcome",
            "actions_required",
        )
        == 0
    )
    assessment = out(capsys)
    assert assessment["review_due_on"] == "2027-01-05"
    assert (
        run(
            db,
            "dse-action-add",
            str(assessment["id"]),
            "--title",
            "Monitor riser",
            "--owner-staff-id",
            supervisor,
            "--due-on",
            "2026-01-20",
        )
        == 0
    )
    action = out(capsys)
    assert run(db, "dse-action-list", "--status", "open", "--as-of", "2026-01-25") == 0
    assert out(capsys)[0]["overdue"] is True
    assert run(db, "dse-action-complete", str(action["id"]), "--completed-on", "2026-01-25") == 0
    assert out(capsys)["days_late"] == 5
    assert run(db, "dse-assessment-list", "--staff-id", staff) == 0
    assert out(capsys)[0]["open_actions"] == 0
    assert run(db, "report-dse", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["never_assessed"] == 1

    # Access: fail quarantines, remedied pass returns, report.
    assert run(db, "access-equipment-add", "--code", "LAD-1", "--kind", "ladder") == 0
    ladder = out(capsys)
    assert (
        run(
            db,
            "access-inspection",
            str(ladder["id"]),
            "--inspected-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--inspected-on",
            "2026-01-05",
            "--defect-detail",
            "cracked rung",
        )
        == 0
    )
    assert out(capsys)["equipment_status"] == "quarantined"
    assert (
        run(
            db,
            "access-inspection",
            str(ladder["id"]),
            "--inspected-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--inspected-on",
            "2026-01-06",
            "--defect-detail",
            "rung replaced",
            "--remedied",
        )
        == 0
    )
    assert out(capsys)["equipment_status"] == "in_service"
    assert run(db, "access-equipment-list", "--as-of", "2026-02-01") == 0
    assert out(capsys)[0]["next_inspection_due_on"] == "2026-04-06"
    assert run(db, "access-inspection-list", str(ladder["id"])) == 0
    assert len(out(capsys)) == 2
    assert run(db, "report-access", "--as-of", "2026-05-01") == 0
    assert out(capsys)["totals"]["inspection_overdue"] == 1

    # Retire paths and health counts.
    assert run(db, "water-outlet-retire", str(outlet["id"]), "--note", "removed") == 0
    capsys.readouterr()
    assert run(db, "emergency-light-retire", str(light["id"]), "--note", "replaced") == 0
    capsys.readouterr()
    assert run(db, "access-equipment-retire", str(ladder["id"]), "--note", "scrapped") == 0
    capsys.readouterr()
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["water_never_flushed"] == 0
    assert health["dse_never_assessed"] == 1
    assert health["access_quarantined"] == 0
