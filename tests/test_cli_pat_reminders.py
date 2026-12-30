"""pat reminders CLI flow: PAT, reminders, parking, library."""

import json

from casebridge import scheduling
from casebridge.cli import main
from casebridge.store import Store
from tests.conftest import ACTOR, make_matter


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_pat_reminders_cli_flow(tmp_path, capsys):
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

    # PAT: add, fail, pass, list, report.
    assert run(db, "pat-appliance-add", "--code", "KET-1", "--kind", "kettle") == 0
    appliance = out(capsys)
    assert (
        run(
            db,
            "pat-test",
            str(appliance["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "fail",
            "--tested-on",
            "2026-01-05",
            "--fault-detail",
            "frayed cable",
        )
        == 0
    )
    assert out(capsys)["appliance_status"] == "out_of_service"
    assert (
        run(
            db,
            "pat-test",
            str(appliance["id"]),
            "--tested-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--tested-on",
            "2026-01-06",
            "--remedied",
        )
        == 0
    )
    assert out(capsys)["appliance_status"] == "in_service"
    assert run(db, "pat-list", "--as-of", "2026-01-07") == 0
    assert out(capsys)[0]["ready"] is True
    assert run(db, "report-pat", "--as-of", "2026-01-07") == 0
    assert out(capsys)["totals"]["ready"] == 1

    # Reminder: seed an appointment through the API, then drive the CLI.
    store = Store(db)
    clinic = {"store": store, "attorney": {"id": int(staff)}}
    person, _intake, matter = make_matter(clinic)
    appointment = scheduling.book_appointment(
        store,
        ACTOR,
        person_id=person["id"],
        staff_id=int(staff),
        starts_at="2026-01-12T10:00+00:00",
        ends_at="2026-01-12T11:00+00:00",
        purpose="review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )
    store.close()
    assert (
        run(
            db,
            "reminder-add",
            "--appointment-id",
            str(appointment["id"]),
            "--scheduled-on",
            "2026-01-10",
            "--channel",
            "in_person",
            "--language",
            "en",
            "--consent-basis",
            "explicit",
        )
        == 0
    )
    reminder = out(capsys)
    assert (
        run(
            db,
            "reminder-attempt",
            str(reminder["id"]),
            "--attempted-by-staff-id",
            staff,
            "--outcome",
            "delivered",
            "--attempted-on",
            "2026-01-10",
            "--max-attempts",
            "3",
        )
        == 0
    )
    assert out(capsys)["reminder_status"] == "sent"
    assert run(db, "reminder-confirm", str(reminder["id"]), "--confirmed-on", "2026-01-11") == 0
    assert out(capsys)["status"] == "confirmed"
    assert run(db, "report-reminders", "--as-of", "2026-01-11") == 0
    assert out(capsys)["totals"]["confirmed"] == 1

    # Parking: bay, permit, overlap refused, report, revoke.
    assert run(db, "parking-bay-add", "--code", "B1", "--kind", "accessible") == 0
    bay = out(capsys)
    assert (
        run(
            db,
            "parking-permit-add",
            str(bay["id"]),
            "--starts-on",
            "2026-01-05",
            "--ends-on",
            "2026-01-31",
            "--staff-id",
            staff,
        )
        == 0
    )
    permit = out(capsys)
    assert (
        run(
            db,
            "parking-permit-add",
            str(bay["id"]),
            "--starts-on",
            "2026-01-10",
            "--ends-on",
            "2026-02-10",
            "--staff-id",
            staff,
        )
        != 0
    )
    capsys.readouterr()
    assert run(db, "report-parking", "--as-of", "2026-01-10") == 0
    assert out(capsys)["totals"]["live_permits"] == 1
    assert (
        run(
            db,
            "parking-permit-revoke",
            str(permit["id"]),
            "--reason",
            "left",
            "--revoked-on",
            "2026-01-15",
        )
        == 0
    )
    assert out(capsys)["status"] == "revoked"

    # Library: item, loan, return late, report.
    assert (
        run(
            db,
            "library-item-add",
            "--code",
            "BK-1",
            "--title",
            "Housing guide",
            "--copies-total",
            "1",
            "--loan-days",
            "14",
        )
        == 0
    )
    item = out(capsys)
    assert (
        run(db, "library-loan", str(item["id"]), "--staff-id", staff, "--loaned-on", "2026-01-05")
        == 0
    )
    loan = out(capsys)
    assert loan["due_on"] == "2026-01-19"
    assert run(db, "library-return", str(loan["id"]), "--returned-on", "2026-01-21") == 0
    assert out(capsys)["days_late"] == 2
    assert run(db, "report-library", "--as-of", "2026-01-21") == 0
    assert out(capsys)["totals"]["available_copies"] == 1
