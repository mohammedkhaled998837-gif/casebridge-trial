"""fume hoists CLI flow: fume cupboards, autoclaves, hoists, dock levellers."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_fume_hoists_cli_flow(tmp_path, capsys):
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

    assert run(db, "fume-cupboard-add", "--code", "FC-1", "--sash-width-mm", "1500") == 0
    cupboard = out(capsys)
    assert (
        run(
            db,
            "fume-cupboard-test",
            str(cupboard["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--flow-monitor-failed",
            "--defects-detail",
            "monitor dark",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["monitor_faulty"] is True
    assert run(db, "report-fume-cupboards", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["monitor_faulty"]) == 1
    assert run(db, "fume-cupboard-test-list", str(cupboard["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "fume-cupboard-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "autoclave-add", "--code", "AC-1") == 0
    autoclave = out(capsys)
    assert (
        run(
            db,
            "autoclave-test",
            str(autoclave["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--peak-temp-c",
            "130",
            "--door-seal-failed",
            "--defects-detail",
            "seal perished",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-autoclaves", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["seal_failed"]) == 1
    assert run(db, "autoclave-test-list", str(autoclave["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "hoist-add", "--code", "H-1", "--safe-working-load-kg", "250") == 0
    hoist = out(capsys)
    assert (
        run(
            db,
            "hoist-test",
            str(hoist["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--tested-on",
            "2026-01-10",
            "--load-test-pct-swl",
            "125",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"
    assert run(db, "report-hoists", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_swl_kg"] == 250
    assert run(db, "hoist-test-list", str(hoist["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "dock-leveller-add", "--code", "DL-1") == 0
    leveller = out(capsys)
    assert (
        run(
            db,
            "dock-leveller-check",
            str(leveller["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--checked-on",
            "2026-01-10",
            "--drift-mm",
            "25",
            "--defects-detail",
            "drifts under load",
        )
        == 0
    )
    assert out(capsys)["status"] == "out_of_service"
    assert run(db, "report-dock-levellers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["drift_high"]) == 1
    assert run(db, "dock-leveller-check-list", str(leveller["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "dock-leveller-list") == 0
    assert len(out(capsys)) == 1
