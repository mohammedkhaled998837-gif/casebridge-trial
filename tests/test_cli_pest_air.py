"""pest air CLI flow: pest, gritting, air quality, continuity."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_pest_air_cli_flow(tmp_path, capsys):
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

    assert run(db, "pest-contract-add", "--code", "PEST-1") == 0
    contract = out(capsys)
    assert (
        run(
            db,
            "pest-visit",
            str(contract["id"]),
            "--visited-by-staff-id",
            staff,
            "--activity-found",
            "high",
            "--visited-on",
            "2026-01-10",
            "--treatment-detail",
            "bait",
        )
        == 0
    )
    assert out(capsys)["status"] == "treatment"
    assert run(db, "report-pest", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["in_treatment"]) == 1

    assert run(db, "salt-store-add", "--code", "SALT-1", "--stock-kg", "200") == 0
    store_row = out(capsys)
    assert (
        run(
            db,
            "gritting-run",
            str(store_row["id"]),
            "--run-by-staff-id",
            staff,
            "--salt-used-kg",
            "60",
            "--forecast-min-c-x10",
            "-10",
            "--gritting-threshold-c-x10",
            "30",
            "--run-on",
            "2026-01-12",
        )
        == 0
    )
    assert out(capsys)["stock_kg"] == 140
    assert run(db, "report-gritting") == 0
    assert out(capsys)["total_stock_kg"] == 140

    assert run(db, "air-monitor-add", "--code", "AIR-1", "--last-calibrated-on", "2026-01-01") == 0
    monitor = out(capsys)
    assert (
        run(
            db,
            "air-reading",
            str(monitor["id"]),
            "--recorded-by-staff-id",
            staff,
            "--co2-ppm",
            "750",
            "--recorded-on",
            "2026-01-13",
        )
        == 0
    )
    assert out(capsys)["band"] == "good"
    assert run(db, "report-air", "--as-of", "2026-01-14") == 0
    assert out(capsys)["poor_air"] == []

    assert (
        run(
            db,
            "continuity-exercise",
            "--reference",
            "BC-1",
            "--led-by-staff-id",
            staff,
            "--exercised-on",
            "2026-01-15",
            "--participants",
            "6",
        )
        == 0
    )
    exercise = out(capsys)
    assert (
        run(
            db,
            "continuity-action-add",
            str(exercise["id"]),
            "--owner-staff-id",
            staff,
            "--action-detail",
            "test generator",
            "--due-on",
            "2026-02-15",
        )
        == 0
    )
    action = out(capsys)
    assert run(db, "report-continuity", "--as-of", "2026-03-01") == 0
    assert len(out(capsys)["overdue_actions"]) == 1
    assert (
        run(db, "continuity-action-complete", str(action["id"]), "--completed-on", "2026-03-02")
        == 0
    )
    assert out(capsys)["status"] == "completed"

    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["pest_in_treatment"] == 1
    assert health["salt_total_stock_kg"] == 140
    assert health["continuity_open_actions"] == 0
