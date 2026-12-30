"""rainwater washers CLI flow: rainwater tanks, pressure washers, dehumidifiers, coolers."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_rainwater_washers_cli_flow(tmp_path, capsys):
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

    assert run(db, "rainwater-tank-add", "--code", "TANK-1", "--capacity-litres", "8000") == 0
    tank = out(capsys)
    assert (
        run(
            db,
            "rainwater-tank-test",
            str(tank["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--gauge-failed",
            "--defects-detail",
            "gauge glass cracked",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    assert run(db, "report-rainwater-tanks", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["gauge_faulty"]) == 1
    assert run(db, "rainwater-tank-test-list", str(tank["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "rainwater-tank-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "pressure-washer-add", "--code", "WASHER-1") == 0
    washer = out(capsys)
    assert (
        run(
            db,
            "pressure-washer-test",
            str(washer["id"]),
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
    assert run(db, "report-pressure-washers", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_flow_litres_per_minute"] == 12

    assert run(db, "dehumidifier-add", "--code", "DEHUM-1") == 0
    unit = out(capsys)
    assert (
        run(
            db,
            "dehumidifier-test",
            str(unit["id"]),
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

    assert run(db, "water-cooler-add", "--code", "COOLER-1") == 0
    cooler = out(capsys)
    assert (
        run(
            db,
            "water-cooler-test",
            str(cooler["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--outlet-temp-c",
            "20",
            "--defects-detail",
            "outlet water warm",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["outlet_temp_excessive"] is True
    assert run(db, "water-cooler-decommission", str(cooler["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
