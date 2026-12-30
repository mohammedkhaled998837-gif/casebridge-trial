"""escalators coldrooms CLI flow: escalators, pressure vessels, cold rooms, vehicle lifts."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_escalators_coldrooms_cli_flow(tmp_path, capsys):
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

    assert run(db, "escalator-add", "--code", "ESC-1", "--capacity-persons-h", "5000") == 0
    escalator = out(capsys)
    assert (
        run(
            db,
            "escalator-test",
            str(escalator["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--handrail-failed",
            "--defects-detail",
            "handrail worn",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["handrail_faulty"] is True
    assert run(db, "report-escalators", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["handrail_faulty"]) == 1
    assert run(db, "escalator-test-list", str(escalator["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "escalator-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "pressure-vessel-add", "--code", "PV-1") == 0
    vessel = out(capsys)
    assert (
        run(
            db,
            "pressure-vessel-test",
            str(vessel["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--tested-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"
    assert run(db, "report-pressure-vessels", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_volume_litres"] == 500

    assert run(db, "cold-room-add", "--code", "CR-1") == 0
    room = out(capsys)
    assert (
        run(
            db,
            "cold-room-test",
            str(room["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--tested-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"

    assert run(db, "vehicle-lift-add", "--code", "VL-1") == 0
    lift = out(capsys)
    assert (
        run(
            db,
            "vehicle-lift-test",
            str(lift["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--arm-wear-pct",
            "18",
            "--defects-detail",
            "arm wear high",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["arm_worn"] is True
    assert run(db, "vehicle-lift-decommission", str(lift["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
