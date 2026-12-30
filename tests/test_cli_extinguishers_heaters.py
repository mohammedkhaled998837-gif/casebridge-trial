"""Extinguishers/heaters CLI: extinguishers, heaters, tail lifts, hoods."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_extinguishers_heaters_cli_flow(tmp_path, capsys):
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

    assert run(db, "fire-extinguisher-add", "--code", "EXT-1", "--capacity-kg", "9") == 0
    extinguisher = out(capsys)
    assert (
        run(
            db,
            "fire-extinguisher-test",
            str(extinguisher["id"]),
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
    assert run(db, "report-fire-extinguishers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["gauge_faulty"]) == 1
    assert run(db, "fire-extinguisher-test-list", str(extinguisher["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "fire-extinguisher-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "water-heater-add", "--code", "HEAT-1") == 0
    plant = out(capsys)
    assert (
        run(
            db,
            "water-heater-test",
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
    assert run(db, "report-water-heaters", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_capacity_litres"] == 300

    assert run(db, "tail-lift-add", "--code", "TAIL-1") == 0
    tower = out(capsys)
    assert (
        run(
            db,
            "tail-lift-test",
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

    assert run(db, "extraction-hood-add", "--code", "HOOD-1") == 0
    hood = out(capsys)
    assert (
        run(
            db,
            "extraction-hood-test",
            str(hood["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--blocked-filter-pct",
            "40",
            "--defects-detail",
            "filter blocked with grease",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["filter_blockage_excessive"] is True
    assert run(db, "extraction-hood-decommission", str(hood["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
