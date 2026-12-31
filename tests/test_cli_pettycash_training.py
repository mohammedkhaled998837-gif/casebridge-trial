"""pettycash training CLI flow: petty cash, supplies, training, originals."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_pettycash_training_cli_flow(tmp_path, capsys):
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

    # Petty cash: float, top-up, spend, reconcile, report.
    assert (
        run(
            db,
            "petty-float-add",
            "--code",
            "PC1",
            "--custodian-staff-id",
            str(attorney["id"]),
            "--limit-cents",
            "200",
            "--opened-on",
            "2026-12-01",
        )
        == 0
    )
    petty = out(capsys)
    assert (
        run(
            db,
            "petty-transaction",
            "--float-id",
            str(petty["id"]),
            "--kind",
            "top_up",
            "--amount-cents",
            "100",
            "--occurred-on",
            "2026-12-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "petty-transaction",
            "--float-id",
            str(petty["id"]),
            "--kind",
            "spend",
            "--amount-cents",
            "25",
            "--category",
            "postage",
            "--description",
            "Stamps",
            "--receipt-ref",
            "R-1",
            "--occurred-on",
            "2026-12-02",
        )
        == 0
    )
    assert out(capsys)["balance_cents"] == 7500
    assert (
        run(
            db,
            "petty-reconcile",
            "--float-id",
            str(petty["id"]),
            "--counted-cents",
            "75",
            "--counter-staff-id",
            str(supervisor["id"]),
            "--counted-on",
            "2026-12-05",
        )
        == 0
    )
    assert out(capsys)["variance_cents"] == 0
    assert run(db, "report-petty", "--as-of", "2026-12-20", "--reconcile-stale-days", "10") == 0
    assert out(capsys)["totals"]["balance_cents"] == 7500

    # Supplies: item, receipt, issue below reorder, report.
    assert (
        run(
            db,
            "supply-item-add",
            "--code",
            "PAPER-A4",
            "--name",
            "A4 paper",
            "--category",
            "printing",
            "--unit",
            "ream",
            "--reorder-level",
            "5",
            "--target-level",
            "20",
        )
        == 0
    )
    item = out(capsys)
    assert (
        run(
            db,
            "supply-movement",
            "--item-id",
            str(item["id"]),
            "--kind",
            "receipt",
            "--quantity",
            "12",
            "--occurred-on",
            "2026-12-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "supply-movement",
            "--item-id",
            str(item["id"]),
            "--kind",
            "issue",
            "--quantity",
            "8",
            "--occurred-on",
            "2026-12-10",
        )
        == 0
    )
    assert out(capsys)["below_reorder"] is True
    assert run(db, "report-supplies", "--as-of", "2026-12-15") == 0
    assert out(capsys)["totals"]["below_reorder"] == 1

    # Training: course, open, book, waitlist, cancel promotes.
    assert (
        run(
            db,
            "training-course-add",
            "--code",
            "ADV-1",
            "--title",
            "Advocacy",
            "--starts-on",
            "2027-01-10",
            "--ends-on",
            "2027-01-11",
            "--capacity",
            "1",
            "--cost-cents",
            "150",
        )
        == 0
    )
    course = out(capsys)
    assert run(db, "training-course-transition", str(course["id"]), "--status", "open") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "training-book",
            "--course-id",
            str(course["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--booked-on",
            "2026-12-20",
        )
        == 0
    )
    first = out(capsys)
    assert first["booking_status"] == "booked"
    assert (
        run(
            db,
            "training-book",
            "--course-id",
            str(course["id"]),
            "--staff-id",
            str(supervisor["id"]),
            "--booked-on",
            "2026-12-21",
        )
        == 0
    )
    assert out(capsys)["booking_status"] == "waitlisted"
    assert (
        run(
            db,
            "training-booking-cancel",
            str(first["booking_id"]),
            "--reason",
            "Court clash",
            "--on",
            "2026-12-22",
        )
        == 0
    )
    assert out(capsys)["booked_count"] == 1
    assert run(db, "report-training", "--as-of", "2026-12-23") == 0
    assert out(capsys)["totals"]["waitlisted"] == 0

    # Originals: person, register, return needs identity check.
    assert (
        run(
            db,
            "person-add",
            "--name",
            "Sam Lee",
            "--language",
            "en",
            "--household-size",
            "3",
            "--monthly-income-cents",
            "2100",
        )
        == 0
    )
    person = out(capsys)
    assert (
        run(
            db,
            "original-register",
            "--reference",
            "ORIG-1",
            "--kind",
            "passport",
            "--received-by-staff-id",
            str(attorney["id"]),
            "--storage-location",
            "Safe shelf 2",
            "--person-id",
            str(person["id"]),
            "--received-on",
            "2026-12-01",
            "--due-return-on",
            "2026-12-10",
        )
        == 0
    )
    document = out(capsys)
    assert (
        run(
            db,
            "original-return",
            str(document["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--returned-to",
            "Sam Lee",
            "--on",
            "2026-12-05",
        )
        == 2
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "original-return",
            str(document["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--returned-to",
            "Sam Lee",
            "--identity-checked",
            "--on",
            "2026-12-05",
        )
        == 0
    )
    assert out(capsys)["status"] == "returned"
    assert run(db, "report-originals", "--as-of", "2026-12-15") == 0
    assert out(capsys)["totals"]["returned"] == 1

    # Health and metrics carry pettycash training counts.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["active_petty_floats"] == 1
    assert health["originals_held"] == 0
    assert main(["--db", str(db), "--country", "United Kingdom", "metrics"]) == 0
    metrics = capsys.readouterr().out
    assert "casebridge_originals_held 0" in metrics
    assert "casebridge_petty_balance_cents 7500" in metrics
