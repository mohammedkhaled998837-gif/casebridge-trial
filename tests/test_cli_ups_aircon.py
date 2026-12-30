"""ups aircon CLI flow: UPS units, intruder alarms, aircon, auto doors."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_ups_aircon_cli_flow(tmp_path, capsys):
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
            "ups-add",
            "--code",
            "UPS-1",
            "--runtime-target-min",
            "30",
            "--battery-health-floor-pct",
            "70",
        )
        == 0
    )
    unit = out(capsys)
    assert (
        run(
            db,
            "ups-test",
            str(unit["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--tested-on",
            "2026-01-10",
            "--battery-health-pct",
            "40",
            "--runtime-min",
            "5",
            "--defects-detail",
            "cells swollen",
        )
        == 0
    )
    assert out(capsys)["status"] == "not_ready"
    assert run(db, "report-ups", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["not_ready"]) == 1
    assert run(db, "ups-test-list", str(unit["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "ups-list", "--status", "not_ready") == 0
    assert len(out(capsys)) == 1

    assert run(db, "intruder-alarm-add", "--code", "ALM-1", "--zones", "8") == 0
    alarm = out(capsys)
    assert (
        run(
            db,
            "intruder-alarm-test",
            str(alarm["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--zones-tested",
            "6",
            "--defects-detail",
            "two zones pending",
        )
        == 0
    )
    assert out(capsys)["zones_untested"] is True
    assert run(db, "report-intruder-alarms", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["zones_untested"]) == 1
    assert run(db, "intruder-alarm-test-list", str(alarm["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "aircon-add", "--code", "AC-1", "--cooling-drop-floor-c-x10", "50") == 0
    ac = out(capsys)
    assert (
        run(
            db,
            "aircon-service",
            str(ac["id"]),
            "--serviced-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--serviced-on",
            "2026-01-10",
            "--supply-temp-c-x10",
            "220",
            "--return-temp-c-x10",
            "240",
            "--defects-detail",
            "weak cooling",
        )
        == 0
    )
    assert out(capsys)["status"] == "poor_cooling"
    assert run(db, "report-aircon", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["poor_cooling"]) == 1
    assert run(db, "aircon-service-list", str(ac["id"])) == 0
    assert out(capsys)[0]["cooling_drop_c_x10"] == 20

    assert (
        run(
            db,
            "auto-door-add",
            "--code",
            "DOOR-1",
            "--door-type",
            "swing",
            "--closing-force-ceiling-n",
            "150",
        )
        == 0
    )
    door = out(capsys)
    assert (
        run(
            db,
            "auto-door-check",
            str(door["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--checked-on",
            "2026-01-10",
            "--sensor-failed",
            "--closing-force-n",
            "210",
            "--defects-detail",
            "sensor dead",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-auto-doors", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["out_of_service"]) == 1
    assert run(db, "auto-door-check-list", str(door["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "auto-door-decommission", str(door["id"]), "--note", "fixed shut") == 0
    assert out(capsys)["status"] == "decommissioned"
