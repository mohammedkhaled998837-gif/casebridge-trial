"""ovens stairlifts CLI flow: commercial ovens, ice machines, stairlifts, cradles."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_ovens_stairlifts_cli_flow(tmp_path, capsys):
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

    assert run(db, "commercial-oven-add", "--code", "OVEN-1", "--trays", "12") == 0
    oven = out(capsys)
    assert (
        run(
            db,
            "commercial-oven-test",
            str(oven["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--display-failed",
            "--defects-detail",
            "display blank",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["display_faulty"] is True
    assert run(db, "report-commercial-ovens", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["display_faulty"]) == 1
    assert run(db, "commercial-oven-test-list", str(oven["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "commercial-oven-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "ice-machine-add", "--code", "ICE-1") == 0
    machine = out(capsys)
    assert (
        run(
            db,
            "ice-machine-test",
            str(machine["id"]),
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
    assert run(db, "report-ice-machines", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_output_kg_per_day"] == 50

    assert run(db, "stairlift-add", "--code", "STAIR-1") == 0
    lift = out(capsys)
    assert (
        run(
            db,
            "stairlift-test",
            str(lift["id"]),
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

    assert run(db, "window-cradle-add", "--code", "CRADLE-1") == 0
    cradle = out(capsys)
    assert (
        run(
            db,
            "window-cradle-test",
            str(cradle["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--damaged-strands",
            "9",
            "--defects-detail",
            "wire rope strands broken",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["strand_damage_excessive"] is True
    assert run(db, "window-cradle-decommission", str(cradle["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
