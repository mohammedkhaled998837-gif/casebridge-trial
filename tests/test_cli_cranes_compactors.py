"""cranes compactors CLI flow: overhead cranes, conveyor belts, roller shutters, compactors."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_cranes_compactors_cli_flow(tmp_path, capsys):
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

    assert run(db, "overhead-crane-add", "--code", "OC-1", "--rated-capacity-kg", "4000") == 0
    crane = out(capsys)
    assert (
        run(
            db,
            "overhead-crane-test",
            str(crane["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--load-test-kg",
            "4000",
            "--horn-failed",
            "--defects-detail",
            "horn silent",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["horn_faulty"] is True
    assert run(db, "report-overhead-cranes", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["horn_faulty"]) == 1
    assert run(db, "overhead-crane-test-list", str(crane["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "overhead-crane-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "conveyor-belt-add", "--code", "CB-1") == 0
    belt = out(capsys)
    assert (
        run(
            db,
            "conveyor-belt-test",
            str(belt["id"]),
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
    assert run(db, "report-conveyor-belts", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_throughput_kg_h"] == 2000

    assert run(db, "roller-shutter-add", "--code", "RS-1") == 0
    shutter = out(capsys)
    assert (
        run(
            db,
            "roller-shutter-test",
            str(shutter["id"]),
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

    assert run(db, "waste-compactor-add", "--code", "WC-1") == 0
    compactor = out(capsys)
    assert (
        run(
            db,
            "waste-compactor-test",
            str(compactor["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--hydraulic-pressure-bar",
            "260",
            "--defects-detail",
            "pressure high",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["pressure_excessive"] is True
    assert run(db, "waste-compactor-decommission", str(compactor["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
