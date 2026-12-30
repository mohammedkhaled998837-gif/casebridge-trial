"""scooters heatpumps CLI flow: mobility scooters, hearing loops, softeners, heat pumps."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_scooters_heatpumps_cli_flow(tmp_path, capsys):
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

    assert run(db, "mobility-scooter-add", "--code", "SCOOTER-1", "--range-km", "36") == 0
    scooter = out(capsys)
    assert (
        run(
            db,
            "mobility-scooter-test",
            str(scooter["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--light-failed",
            "--defects-detail",
            "rear light blank",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["light_faulty"] is True
    assert run(db, "report-mobility-scooters", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["light_faulty"]) == 1
    assert run(db, "mobility-scooter-test-list", str(scooter["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "mobility-scooter-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "hearing-loop-add", "--code", "LOOP-1") == 0
    loop = out(capsys)
    assert (
        run(
            db,
            "hearing-loop-test",
            str(loop["id"]),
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
    assert run(db, "report-hearing-loops", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_seats_covered"] == 40

    assert run(db, "water-softener-add", "--code", "SOFTENER-1") == 0
    softener = out(capsys)
    assert (
        run(
            db,
            "water-softener-test",
            str(softener["id"]),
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

    assert run(db, "heat-pump-add", "--code", "HEATPUMP-1") == 0
    pump = out(capsys)
    assert (
        run(
            db,
            "heat-pump-test",
            str(pump["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--refrigerant-leak-grams",
            "200",
            "--defects-detail",
            "refrigerant leak at valve",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["refrigerant_leak_excessive"] is True
    assert run(db, "heat-pump-decommission", str(pump["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
