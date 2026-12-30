"""forklifts extractors CLI flow: forklifts, pallet racking, access platforms, extractors."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_forklifts_extractors_cli_flow(tmp_path, capsys):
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

    assert run(db, "forklift-add", "--code", "FL-1", "--rated-capacity-kg", "2000") == 0
    truck = out(capsys)
    assert (
        run(
            db,
            "forklift-test",
            str(truck["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--load-test-kg",
            "2000",
            "--beacon-failed",
            "--defects-detail",
            "beacon dark",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    assert run(db, "report-forklifts", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["beacon_faulty"]) == 1
    assert run(db, "forklift-test-list", str(truck["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "forklift-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "pallet-racking-add", "--code", "RK-1") == 0
    bay = out(capsys)
    assert (
        run(
            db,
            "pallet-racking-check",
            str(bay["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--checked-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "in_use"
    assert run(db, "report-pallet-racking", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_pallet_positions"] == 24

    assert run(db, "access-platform-add", "--code", "AP-1") == 0
    platform = out(capsys)
    assert (
        run(
            db,
            "access-platform-test",
            str(platform["id"]),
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

    assert run(db, "dust-extractor-add", "--code", "DE-1") == 0
    extractor = out(capsys)
    assert (
        run(
            db,
            "dust-extractor-test",
            str(extractor["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--capture-velocity-cm-s",
            "20",
            "--defects-detail",
            "weak capture",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["velocity_low"] is True
    assert run(db, "dust-extractor-decommission", str(extractor["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
