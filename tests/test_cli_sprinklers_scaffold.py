"""sprinklers scaffold CLI flow: fire sprinklers, pool plants, scaffold towers, welding sets."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_sprinklers_scaffold_cli_flow(tmp_path, capsys):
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

    assert run(db, "fire-sprinkler-add", "--code", "SPR-1", "--protected-area-m2", "1200") == 0
    sprinkler = out(capsys)
    assert (
        run(
            db,
            "fire-sprinkler-test",
            str(sprinkler["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--gauge-failed",
            "--defects-detail",
            "gauge stuck",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    assert run(db, "report-fire-sprinklers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["gauge_faulty"]) == 1
    assert run(db, "fire-sprinkler-test-list", str(sprinkler["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "fire-sprinkler-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "pool-plant-add", "--code", "POOL-1") == 0
    plant = out(capsys)
    assert (
        run(
            db,
            "pool-plant-test",
            str(plant["id"]),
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
    assert run(db, "report-pool-plants", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_pool_volume_m3"] == 250

    assert run(db, "scaffold-tower-add", "--code", "SCAF-1") == 0
    tower = out(capsys)
    assert (
        run(
            db,
            "scaffold-tower-test",
            str(tower["id"]),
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

    assert run(db, "welding-set-add", "--code", "WELD-1") == 0
    welding = out(capsys)
    assert (
        run(
            db,
            "welding-set-test",
            str(welding["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--damaged-cables",
            "2",
            "--defects-detail",
            "cable sheath cut",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["cable_damage_excessive"] is True
    assert run(db, "welding-set-decommission", str(welding["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
