"""lightning compressors CLI flow: lightning, compressors, fuel tanks, showers."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_lightning_compressors_cli_flow(tmp_path, capsys):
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

    assert run(db, "lightning-add", "--code", "LPS-1", "--down-conductors", "4") == 0
    system = out(capsys)
    assert (
        run(
            db,
            "lightning-inspect",
            str(system["id"]),
            "--inspected-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--inspected-on",
            "2026-01-10",
            "--conductors-failed",
            "1",
            "--earth-resistance-ohms-x10",
            "180",
            "--defects-detail",
            "conductor severed",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-lightning", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["out_of_service"]) == 1
    assert run(db, "lightning-inspection-list", str(system["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "lightning-list", "--status", "out_of_service") == 0
    assert len(out(capsys)) == 1

    assert run(db, "compressor-add", "--code", "CMP-1") == 0
    unit = out(capsys)
    assert (
        run(
            db,
            "compressor-examine",
            str(unit["id"]),
            "--examined-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--examined-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"
    assert run(db, "report-compressors", "--as-of", "2026-01-11") == 0
    assert out(capsys)["in_use_receiver_litres"] == 500
    assert run(db, "compressor-examination-list", str(unit["id"])) == 0
    assert len(out(capsys)) == 1

    assert (
        run(
            db,
            "fuel-tank-add",
            "--code",
            "TANK-1",
            "--capacity-litres",
            "5000",
            "--bund-capacity-litres",
            "5000",
        )
        == 0
    )
    tank = out(capsys)
    assert tank["bund_adequate"] is False
    assert (
        run(
            db,
            "fuel-tank-inspect",
            str(tank["id"]),
            "--inspected-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--inspected-on",
            "2026-01-10",
            "--level-pct",
            "10",
        )
        == 0
    )
    assert out(capsys)["low_fuel"] is True
    assert run(db, "report-fuel-tanks", "--as-of", "2026-01-11") == 0
    report = out(capsys)
    assert len(report["bund_inadequate"]) == 1 and len(report["low_fuel"]) == 1
    assert run(db, "fuel-tank-list", "--fuel-type", "diesel") == 0
    assert len(out(capsys)) == 1

    assert run(db, "emergency-shower-add", "--code", "SHW-1") == 0
    shower = out(capsys)
    assert (
        run(
            db,
            "emergency-shower-check",
            str(shower["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--checked-on",
            "2026-01-10",
            "--shower-flow-x10",
            "500",
            "--access-blocked",
            "--defects-detail",
            "access blocked",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-emergency-showers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["out_of_service"]) == 1
    assert run(db, "emergency-shower-check-list", str(shower["id"])) == 0
    assert len(out(capsys)) == 1
