"""translation archive CLI flow: translation, archive, vehicles, adjustments."""

import json

from casebridge.cli import main


def _pin_health_day(monkeypatch, day):
    """Pin health's SQL today (SQLite date('now')) to the scenario day."""
    from casebridge import observability

    real_declared = observability.declared_counts
    real_equipment = observability.equipment_counts

    def declared(conn, specs):
        return real_declared(
            conn,
            tuple(
                spec.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
                for spec in specs
            ),
        )

    class _Conn:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *args):
            sql = (
                sql.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
            )
            return self._conn.execute(sql, *args)

    monkeypatch.setattr(observability, "declared_counts", declared)
    monkeypatch.setattr(
        observability, "equipment_counts", lambda specs, conn: real_equipment(specs, _Conn(conn))
    )


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_translation_archive_cli_flow(tmp_path, capsys, monkeypatch):
    _pin_health_day(monkeypatch, "2027-05-21")
    db = tmp_path / "clinic.db"
    assert run(db, "init") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "staff-add",
            "--name",
            "Sue Park",
            "--role",
            "supervisor",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    supervisor = out(capsys)
    assert (
        run(
            db,
            "staff-add",
            "--name",
            "Ana Ruiz",
            "--role",
            "attorney",
            "--languages",
            "en,es",
            "--capacity",
            "20",
        )
        == 0
    )
    attorney = out(capsys)
    assert (
        run(
            db,
            "person-add",
            "--name",
            "Sam Lee",
            "--language",
            "ar",
            "--household-size",
            "3",
            "--monthly-income-cents",
            "2100",
        )
        == 0
    )
    person = out(capsys)

    # Translation: add, start, deliver, check by second staff, report.
    assert (
        run(
            db,
            "translation-job-add",
            "--code",
            "TR-1",
            "--requested-by-staff-id",
            str(attorney["id"]),
            "--source-language",
            "en",
            "--target-language",
            "ar",
            "--due-on",
            "2026-12-10",
            "--word-count",
            "1000",
            "--quoted-cost-cents",
            "120",
            "--person-id",
            str(person["id"]),
        )
        == 0
    )
    job = out(capsys)
    assert run(db, "translation-job-start", str(job["id"])) == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "translation-job-deliver",
            str(job["id"]),
            "--on",
            "2026-12-09",
            "--actual-cost-cents",
            "150",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "translation-job-check",
            str(job["id"]),
            "--checked-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-12-09",
        )
        == 0
    )
    assert out(capsys)["status"] == "checked"
    assert run(db, "report-translation", "--as-of", "2026-12-10") == 0
    assert out(capsys)["totals"]["checked"] == 1

    # Archive: box, retrieval cycle, report.
    assert (
        run(
            db,
            "archive-box-add",
            "--code",
            "BOX-1",
            "--sealed-on",
            "2020-01-15",
            "--retention-review-on",
            "2026-01-15",
            "--file-count",
            "40",
        )
        == 0
    )
    box = out(capsys)
    assert (
        run(
            db,
            "archive-retrieval-request",
            "--box-id",
            str(box["id"]),
            "--requested-by-staff-id",
            str(attorney["id"]),
            "--requested-on",
            "2026-12-01",
            "--due-back-on",
            "2026-12-15",
        )
        == 0
    )
    retrieval = out(capsys)
    assert (
        run(
            db,
            "archive-retrieval-record",
            str(retrieval["id"]),
            "--outcome",
            "received",
            "--on",
            "2026-12-03",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "archive-retrieval-record",
            str(retrieval["id"]),
            "--outcome",
            "returned",
            "--on",
            "2026-12-10",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-archive", "--as-of", "2026-12-11") == 0
    assert out(capsys)["totals"]["destruction_eligible"] == 1

    # Vehicles: add, book, complete, defect, report.
    assert (
        run(
            db,
            "vehicle-add",
            "--code",
            "VAN-1",
            "--odometer-km",
            "50000",
            "--inspection-due-on",
            "2027-06-01",
            "--insurance-due-on",
            "2027-06-01",
        )
        == 0
    )
    vehicle = out(capsys)
    assert (
        run(
            db,
            "vehicle-book",
            "--vehicle-id",
            str(vehicle["id"]),
            "--driver-staff-id",
            str(attorney["id"]),
            "--starts-at",
            "2026-12-05T09:00:00+00:00",
            "--ends-at",
            "2026-12-05T12:00:00+00:00",
        )
        == 0
    )
    booking = out(capsys)
    assert (
        run(
            db,
            "vehicle-booking-complete",
            str(booking["id"]),
            "--start-odometer-km",
            "50000",
            "--end-odometer-km",
            "50120",
        )
        == 0
    )
    assert out(capsys)["distance_km"] == 120
    assert (
        run(
            db,
            "vehicle-defect-report",
            "--vehicle-id",
            str(vehicle["id"]),
            "--reported-by-staff-id",
            str(attorney["id"]),
            "--severity",
            "minor",
            "--description",
            "mirror loose",
            "--reported-on",
            "2026-12-05",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-vehicles", "--as-of", "2026-12-06") == 0
    assert out(capsys)["totals"]["distance_km"] == 120

    # Adjustments: add, decide, review, report.
    assert (
        run(
            db,
            "adjustment-add",
            "--kind",
            "document_format",
            "--detail",
            "large print",
            "--person-id",
            str(person["id"]),
            "--requested-on",
            "2026-12-01",
        )
        == 0
    )
    adjustment = out(capsys)
    assert (
        run(
            db,
            "adjustment-decide",
            str(adjustment["id"]),
            "--outcome",
            "agreed",
            "--review-on",
            "2027-06-01",
            "--on",
            "2026-12-02",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "adjustment-review",
            str(adjustment["id"]),
            "--reviewed-by-staff-id",
            str(supervisor["id"]),
            "--outcome",
            "continue",
            "--next-review-on",
            "2027-12-01",
            "--on",
            "2027-05-20",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-adjustments", "--as-of", "2027-05-21") == 0
    assert out(capsys)["totals"]["agreed"] == 1

    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["translation_open_jobs"] == 0
    assert health["vehicles_bookable"] == 1
