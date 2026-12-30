"""firedoors dishwashers CLI flow: fire doors, car park barriers, dishwashers, dryers."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_firedoors_dishwashers_cli_flow(tmp_path, capsys):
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

    assert run(db, "fire-door-add", "--code", "FDOOR-1", "--door-width-mm", "1000") == 0
    door = out(capsys)
    assert (
        run(
            db,
            "fire-door-test",
            str(door["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--signage-failed",
            "--defects-detail",
            "sign missing",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "in_use" and result["signage_faulty"] is True
    assert run(db, "report-fire-doors", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["signage_faulty"]) == 1
    assert run(db, "fire-door-test-list", str(door["id"])) == 0
    assert len(out(capsys)) == 1
    assert run(db, "fire-door-list", "--status", "in_use") == 0
    assert len(out(capsys)) == 1

    assert run(db, "car-park-barrier-add", "--code", "BAR-1") == 0
    barrier = out(capsys)
    assert (
        run(
            db,
            "car-park-barrier-test",
            str(barrier["id"]),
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
    assert run(db, "report-car-park-barriers", "--as-of", "2026-01-11") == 0
    assert out(capsys)["available_boom_length_mm"] == 4000

    assert run(db, "commercial-dishwasher-add", "--code", "DISH-1") == 0
    washer = out(capsys)
    assert (
        run(
            db,
            "commercial-dishwasher-test",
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

    assert run(db, "laundry-dryer-add", "--code", "DRY-1") == 0
    dryer = out(capsys)
    assert (
        run(
            db,
            "laundry-dryer-test",
            str(dryer["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--tested-on",
            "2026-01-10",
            "--lint-blockage-pct",
            "60",
            "--defects-detail",
            "lint trap blocked",
        )
        == 0
    )
    result = out(capsys)
    assert result["status"] == "out_of_service" and result["lint_blockage_excessive"] is True
    assert run(db, "laundry-dryer-decommission", str(dryer["id"]), "--note", "retired") == 0
    assert out(capsys)["status"] == "decommissioned"
