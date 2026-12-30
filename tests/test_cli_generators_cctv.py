"""generators cctv CLI flow: generators, EV chargers, CCTV, solar arrays."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_generators_cctv_cli_flow(tmp_path, capsys):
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

    assert run(db, "generator-add", "--code", "GEN-1") == 0
    gen = out(capsys)
    assert (
        run(
            db,
            "generator-test",
            str(gen["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--tested-on",
            "2026-01-10",
            "--start-failed",
            "--defects-detail",
            "starter motor",
        )
        == 0
    )
    assert out(capsys)["status"] == "not_ready"
    assert run(db, "report-generators", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["not_ready"]) == 1
    assert run(db, "generator-test-list", str(gen["id"])) == 0
    assert len(out(capsys)) == 1

    assert run(db, "ev-charger-add", "--code", "EV-1", "--connector", "ccs") == 0
    charger = out(capsys)
    assert (
        run(
            db,
            "ev-charger-inspect",
            str(charger["id"]),
            "--inspected-by-staff-id",
            staff,
            "--outcome",
            "advisory",
            "--inspected-on",
            "2026-01-10",
            "--defects-detail",
            "worn holster",
        )
        == 0
    )
    assert out(capsys)["latest_outcome"] == "advisory"
    assert run(db, "report-ev-chargers", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["advisory"]) == 1

    assert run(db, "cctv-camera-add", "--code", "CAM-1") == 0
    camera = out(capsys)
    assert (
        run(
            db,
            "cctv-check",
            str(camera["id"]),
            "--checked-by-staff-id",
            staff,
            "--checked-on",
            "2026-01-10",
            "--retention-days-observed",
            "12",
        )
        == 0
    )
    assert out(capsys)["latest_verdict"] == "short_retention"
    assert run(db, "report-cctv", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["retention_short"]) == 1

    assert (
        run(
            db,
            "solar-array-add",
            "--code",
            "PV-1",
            "--fault-ratio-pct",
            "50",
            "--underperforming-ratio-pct",
            "80",
        )
        == 0
    )
    array = out(capsys)
    assert (
        run(
            db,
            "solar-reading",
            str(array["id"]),
            "--recorded-by-staff-id",
            staff,
            "--generation-kwh-x10",
            "700",
            "--expected-kwh-x10",
            "1000",
            "--recorded-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["latest_verdict"] == "underperforming"
    assert run(db, "report-solar", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["underperforming"]) == 1
    assert run(db, "solar-array-list") == 0
    assert len(out(capsys)) == 1
