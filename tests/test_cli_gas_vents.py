"""gas vents CLI flow: gas detectors, dampers, vents, sewage pumps."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_gas_vents_cli_flow(tmp_path, capsys):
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

    assert run(db, "gas-detector-add", "--code", "GAS-1", "--sensor-count", "4") == 0
    detector = out(capsys)
    assert (
        run(
            db,
            "gas-detector-calibrate",
            str(detector["id"]),
            "--calibrated-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--calibrated-on",
            "2026-01-10",
            "--zero-drift-pct",
            "9",
            "--defects-detail",
            "zero drifting up",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["drift_high"] is True
    assert run(db, "report-gas-detectors", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["drift_high"]) == 1
    assert run(db, "gas-detector-calibration-list", str(detector["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "gas-detector-list", "--gas-type", "methane") == 0
    assert len(out(capsys)) == 1

    assert run(db, "fire-damper-add", "--code", "FD-1") == 0
    damper = out(capsys)
    assert damper["duct_area_m2_x100"] == 24
    assert (
        run(
            db,
            "fire-damper-test",
            str(damper["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--blades-closed-pct",
            "60",
            "--obstruction-found",
            "--defects-detail",
            "cable tray through duct",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-fire-dampers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["obstructed"]) == 1
    assert run(db, "fire-damper-test-list", str(damper["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "fire-damper-list", "--status", "out_of_service") == 0
    assert len(out(capsys)) == 1

    assert run(db, "smoke-vent-add", "--code", "AOV-1", "--vent-area-m2-x100", "150") == 0
    vent = out(capsys)
    assert (
        run(
            db,
            "smoke-vent-test",
            str(vent["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--tested-on",
            "2026-01-10",
            "--opening-angle-deg",
            "90",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"
    assert run(db, "report-smoke-vents", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_area_m2_x100"] == 150
    assert run(db, "smoke-vent-test-list", str(vent["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "sewage-pump-add", "--code", "SP-1") == 0
    station = out(capsys)
    assert (
        run(
            db,
            "sewage-pump-check",
            str(station["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--checked-on",
            "2026-01-10",
            "--pumps-running",
            "1",
            "--pumps-failed",
            "1",
            "--level-pct",
            "85",
            "--defects-detail",
            "duty pump tripped",
        )
        == 0
    )
    result = out(capsys)
    assert result["degraded"] is True and result["high_level"] is True
    assert result["stored_litres"] == 1700
    assert run(db, "report-sewage-pumps", "--as-of", "2026-01-11") == 0
    report = out(capsys)
    assert len(report["degraded"]) == 1 and len(report["high_level"]) == 1
    assert run(db, "sewage-pump-check-list", str(station["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 50
    assert health["fire_dampers_out_of_service"] == 1
    assert health["gas_detectors_out_of_service"] == 0
