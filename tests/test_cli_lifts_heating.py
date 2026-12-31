"""lifts heating CLI flow: lifts, heating, kitchen fridges, defibrillators."""

import json

from casebridge.cli import main


def _pin_equipment_day(monkeypatch, day):
    """Pin the equipment engine's today to the scenario day."""
    from datetime import date

    from casebridge import equipment_engine

    class _FixedDate(date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(day)

    monkeypatch.setattr(equipment_engine, "date", _FixedDate)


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
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_lifts_heating_cli_flow(tmp_path, capsys, monkeypatch):
    _pin_equipment_day(monkeypatch, "2026-01-11")
    _pin_health_day(monkeypatch, "2026-01-11")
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

    assert run(db, "lift-add", "--code", "LIFT-1") == 0
    lift = out(capsys)
    assert (
        run(
            db,
            "lift-service",
            str(lift["id"]),
            "--serviced-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--serviced-on",
            "2026-01-10",
            "--defects-detail",
            "door sensor",
        )
        == 0
    )
    assert out(capsys)["status"] == "isolated"
    assert run(db, "report-lifts", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["isolated"]) == 1

    assert run(db, "boiler-add", "--code", "BOILER-1") == 0
    boiler = out(capsys)
    assert (
        run(
            db,
            "heating-check",
            str(boiler["id"]),
            "--checked-by-staff-id",
            staff,
            "--flow-temp-c",
            "78",
            "--pressure-bar-x10",
            "15",
            "--checked-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["verdict"] == "caution"
    assert run(db, "report-heating", "--as-of", "2026-01-11") == 0
    assert len(out(capsys)["caution"]) == 1

    assert run(db, "fridge-add", "--code", "FRIDGE-1", "--target-max-c-x10", "50") == 0
    fridge = out(capsys)
    for day in ("2026-01-10", "2026-01-11"):
        assert (
            run(
                db,
                "fridge-log",
                str(fridge["id"]),
                "--recorded-by-staff-id",
                staff,
                "--temp-c-x10",
                "80",
                "--recorded-on",
                day,
                "--action-detail",
                "checked seal",
            )
            == 0
        )
        capsys.readouterr()
    assert run(db, "report-fridges", "--as-of", "2026-01-12") == 0
    assert len(out(capsys)["quarantined"]) == 1

    assert (
        run(
            db,
            "defibrillator-add",
            "--code",
            "AED-1",
            "--pads-expire-on",
            "2027-06-01",
            "--battery-expire-on",
            "2028-01-01",
            "--check-interval-days",
            "30",
        )
        == 0
    )
    unit = out(capsys)
    assert (
        run(
            db,
            "defibrillator-check",
            str(unit["id"]),
            "--checked-by-staff-id",
            staff,
            "--self-test",
            "pass",
            "--checked-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["ready"] is True
    assert run(db, "report-defibrillators", "--as-of", "2026-01-11") == 0
    assert out(capsys)["not_ready"] == []

    # Health carries lifts heating counts and schema 27.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 50
    assert health["lifts_isolated"] == 1
    assert health["fridges_quarantined"] == 1
