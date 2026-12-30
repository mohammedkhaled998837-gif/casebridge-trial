"""rooms appraisals CLI flow: rooms, appraisals, travel, keys."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_rooms_appraisals_cli_flow(tmp_path, capsys):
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
    assert run(db, "premises-add", "--name", "Main office") == 0
    premises = out(capsys)

    # Rooms: add, book, clash refused, availability, report.
    assert (
        run(
            db,
            "room-add",
            "--premises-id",
            str(premises["id"]),
            "--code",
            "R1",
            "--name",
            "Interview 1",
            "--capacity",
            "3",
            "--confidential",
            "--step-free",
        )
        == 0
    )
    room = out(capsys)
    assert (
        run(
            db,
            "room-book",
            "--room-id",
            str(room["id"]),
            "--title",
            "Client meeting",
            "--starts-at",
            "2027-01-10T10:00:00+00:00",
            "--ends-at",
            "2027-01-10T11:00:00+00:00",
            "--booked-by-staff-id",
            str(attorney["id"]),
            "--min-booking-minutes",
            "15",
            "--max-booking-minutes",
            "720",
        )
        == 0
    )
    booking = out(capsys)
    assert booking["duration_minutes"] == 60
    assert (
        run(
            db,
            "room-book",
            "--room-id",
            str(room["id"]),
            "--title",
            "Clash",
            "--starts-at",
            "2027-01-10T10:30:00+00:00",
            "--ends-at",
            "2027-01-10T11:30:00+00:00",
            "--booked-by-staff-id",
            str(attorney["id"]),
            "--min-booking-minutes",
            "15",
            "--max-booking-minutes",
            "720",
        )
        != 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "room-available",
            "--starts-at",
            "2027-01-10T10:00:00+00:00",
            "--ends-at",
            "2027-01-10T11:00:00+00:00",
            "--min-booking-minutes",
            "15",
            "--max-booking-minutes",
            "720",
        )
        == 0
    )
    assert out(capsys) == []
    assert run(db, "room-booking-resolve", str(booking["id"]), "--outcome", "completed") == 0
    capsys.readouterr()
    assert run(db, "report-rooms", "--as-of", "2027-01-15") == 0
    assert out(capsys)["totals"]["rooms"] == 1

    # Appraisals: cycle, schedule, objective, hold, complete, report.
    assert (
        run(
            db,
            "appraisal-cycle-add",
            "--code",
            "FY26",
            "--title",
            "FY26",
            "--period-start",
            "2025-04-01",
            "--period-end",
            "2026-03-31",
            "--due-on",
            "2026-04-30",
        )
        == 0
    )
    cycle = out(capsys)
    assert run(db, "appraisal-cycle-transition", str(cycle["id"]), "--status", "open") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "appraisal-schedule",
            "--cycle-id",
            str(cycle["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--reviewer-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    appraisal = out(capsys)
    assert (
        run(
            db,
            "appraisal-objective-add",
            "--appraisal-id",
            str(appraisal["id"]),
            "--title",
            "Clear backlog",
            "--weight-pct",
            "100",
        )
        == 0
    )
    objective = out(capsys)["objectives"][0]
    assert run(db, "appraisal-self-review", str(appraisal["id"]), "--on", "2026-04-01") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "appraisal-hold",
            str(appraisal["id"]),
            "--rating",
            "meets",
            "--held-on",
            "2026-04-10",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "appraisal-objective-outcome", str(objective["id"]), "--outcome", "achieved") == 0
    )
    capsys.readouterr()
    assert run(db, "appraisal-complete", str(appraisal["id"])) == 0
    assert out(capsys)["status"] == "completed"
    assert run(db, "report-appraisals", "--as-of", "2026-05-01") == 0
    report = out(capsys)
    assert report["totals"]["completed_appraisals"] == 1
    assert report["rating_counts"]["meets"] == 1

    # Travel: claim, submit, approve, pay, summary.
    assert (
        run(
            db,
            "travel-claim-add",
            "--reference",
            "TRV-1",
            "--staff-id",
            str(attorney["id"]),
            "--purpose",
            "Court cover",
            "--travelled-on",
            "2026-12-01",
            "--distance-km",
            "40",
            "--rate-cents-per-km",
            "45",
            "--other-costs-cents",
            "6",
        )
        == 0
    )
    claim = out(capsys)
    assert claim["total_cents"] == 2400
    assert run(db, "travel-claim-submit", str(claim["id"]), "--on", "2026-12-02") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "travel-claim-decide",
            str(claim["id"]),
            "--decision",
            "approved",
            "--approver-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-12-05",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "travel-claim-pay", str(claim["id"]), "--on", "2026-12-20") == 0
    assert out(capsys)["status"] == "paid"
    assert run(db, "travel-summary") == 0
    assert out(capsys)["totals"]["total_cents"] == 2400
    assert (
        run(
            db,
            "report-travel",
            "--as-of",
            "2026-12-25",
            "--decision-target-days",
            "14",
            "--payment-target-days",
            "30",
        )
        == 0
    )
    assert out(capsys)["totals"]["paid_cents"] == 2400

    # Keys: add, issue, audit, return, report.
    assert (
        run(
            db,
            "key-add",
            "--code",
            "K1",
            "--label",
            "Front door",
            "--premises-id",
            str(premises["id"]),
        )
        == 0
    )
    key = out(capsys)
    assert (
        run(
            db,
            "key-issue",
            "--key-id",
            str(key["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--issued-on",
            "2026-12-01",
            "--due-back-on",
            "2026-12-08",
        )
        == 0
    )
    assert out(capsys)["holder_name"] == "Ana Ruiz"
    assert run(db, "key-audit", "--codes", "K1") == 0
    audit = out(capsys)
    assert audit["clean"] is False
    assert audit["status_mismatch"][0]["code"] == "K1"
    assert run(db, "key-return", "--key-id", str(key["id"]), "--returned-on", "2026-12-05") == 0
    capsys.readouterr()
    assert run(db, "report-keys", "--as-of", "2026-12-25") == 0
    assert out(capsys)["totals"]["available"] == 1

    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 44
