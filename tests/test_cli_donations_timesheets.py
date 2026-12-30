"""donations timesheets CLI flow: donations, timesheets, disbursements, IT access."""

import json

import pytest

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_donations_timesheets_cli_flow(tmp_path, capsys):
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

    # Donations: appeal, donor, gift, thank, pledge, report.
    assert (
        run(
            db,
            "appeal-add",
            "--code",
            "WINTER26",
            "--title",
            "Winter appeal",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-03-31",
            "--target-cents",
            "1000",
        )
        == 0
    )
    appeal = out(capsys)
    assert run(db, "appeal-transition", str(appeal["id"]), "--status", "active") == 0
    capsys.readouterr()
    assert run(db, "donor-add", "--name", "Pat Donor") == 0
    donor = out(capsys)
    assert (
        run(
            db,
            "donation-record",
            "--amount-cents",
            "50",
            "--received-on",
            "2026-01-10",
            "--donor-id",
            str(donor["id"]),
            "--appeal-id",
            str(appeal["id"]),
            "--gift-aid-declared",
        )
        == 0
    )
    gift = out(capsys)
    assert run(db, "donation-thank", str(gift["id"]), "--on", "2026-01-12") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "pledge-add",
            "--donor-id",
            str(donor["id"]),
            "--amount-cents",
            "10",
            "--starts-on",
            "2026-02-01",
        )
        == 0
    )
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        run(db, "report-donations", "--as-of", "2026-02-15")
    assert excinfo.value.code == 2
    assert "--thank-target-days" in capsys.readouterr().err
    assert run(db, "report-donations", "--as-of", "2026-02-15", "--thank-target-days", "7") == 0
    report = out(capsys)
    assert report["totals"]["received_cents"] == 5_000
    assert report["totals"]["overdue_pledges"] == 1

    # Timesheets: create, entry, submit, approve, lock, report.
    assert (
        run(
            db,
            "timesheet-create",
            "--staff-id",
            str(attorney["id"]),
            "--week-start-on",
            "2026-01-05",
            "--contracted-minutes",
            "480",
            "--max-week-minutes",
            "4800",
        )
        == 0
    )
    sheet = out(capsys)
    assert (
        run(
            db,
            "timesheet-entry-add",
            "--timesheet-id",
            str(sheet["id"]),
            "--work-date",
            "2026-01-05",
            "--minutes",
            "540",
            "--max-day-minutes",
            "960",
            "--max-week-minutes",
            "4800",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "timesheet-submit", str(sheet["id"]), "--on", "2026-01-12") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "timesheet-decide",
            str(sheet["id"]),
            "--decision",
            "approved",
            "--decided-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-01-13",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "timesheet-lock", str(sheet["id"]), "--on", "2026-01-31") == 0
    capsys.readouterr()
    assert run(db, "report-timesheets", "--week-start-on", "2026-01-05") == 0
    assert out(capsys)["totals"]["approved_overtime_minutes"] == 60

    # A matter for disbursements, through the normal intake path.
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
            "intake-add",
            "--person-id",
            str(person["id"]),
            "--issue",
            "housing",
            "--summary",
            "Eviction notice",
            "--received-on",
            "2026-01-05",
        )
        == 0
    )
    intake = out(capsys)
    assert (
        run(
            db,
            "intake-screen",
            str(intake["id"]),
            "--screener-id",
            str(attorney["id"]),
            "--choices-file",
            "examples/workday/clinic-choices.json",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "intake-accept",
            str(intake["id"]),
            "--title",
            "Lee housing matter",
            "--opened-on",
            "2026-01-06",
            "--lead-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    matter = out(capsys)

    # Disbursements and a client expense claim.
    assert (
        run(
            db,
            "disbursement-request",
            "--matter-id",
            str(matter["id"]),
            "--description",
            "Court fee",
            "--amount-cents",
            "120",
            "--requested-by-staff-id",
            str(attorney["id"]),
            "--category",
            "court_fee",
            "--incurred-on",
            "2026-01-10",
        )
        == 0
    )
    item = out(capsys)
    assert (
        run(
            db,
            "disbursement-decide",
            "--choices-file",
            "examples/workday/clinic-choices.json",
            str(item["id"]),
            "--decision",
            "approved",
            "--decided-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-01-12",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "disbursement-pay", str(item["id"]), "--on", "2026-01-15") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "expense-claim-submit",
            "--choices-file",
            "examples/workday/clinic-choices.json",
            "--person-id",
            str(person["id"]),
            "--matter-id",
            str(matter["id"]),
            "--description",
            "Bus fare",
            "--amount-cents",
            "6",
            "--expense-on",
            "2026-01-20",
        )
        == 0
    )
    claim = out(capsys)
    assert (
        run(
            db,
            "expense-claim-decide",
            "--choices-file",
            "examples/workday/clinic-choices.json",
            str(claim["id"]),
            "--decision",
            "approved",
            "--decided-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-01-21",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "expense-claim-pay", str(claim["id"]), "--on", "2026-01-22") == 0
    capsys.readouterr()
    assert run(db, "matter-costs", "--matter-id", str(matter["id"])) == 0
    costs = out(capsys)
    assert costs["totals"]["paid_cents"] == 12_000
    assert costs["totals"]["client_expense_paid_cents"] == 600
    assert run(db, "report-disbursements", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["outstanding_cents"] == 12_000

    # IT access: system, grant, review, deprovision, report.
    assert (
        run(
            db,
            "it-system-add",
            "--name",
            "Case Manager Pro",
            "--category",
            "case_management",
            "--owner-staff-id",
            str(supervisor["id"]),
            "--criticality",
            "critical",
            "--licence-seats",
            "5",
            "--licence-renewal-on",
            "2026-06-01",
        )
        == 0
    )
    system = out(capsys)
    assert (
        run(
            db,
            "access-grant",
            "--system-id",
            str(system["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--granted-on",
            "2026-01-10",
            "--granted-by-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "access-review-create",
            "--system-id",
            str(system["id"]),
            "--reviewer-staff-id",
            str(attorney["id"]),
            "--due-on",
            "2026-02-01",
        )
        == 0
    )
    review = out(capsys)
    assert (
        run(
            db,
            "access-review-decide",
            str(review["items"][0]["id"]),
            "--decision",
            "keep",
            "--on",
            "2026-01-20",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "access-review-resolve",
            str(review["id"]),
            "--status",
            "completed",
            "--on",
            "2026-01-21",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-it-access", "--renewal-window-days", "30", "--as-of", "2026-01-22") == 0
    assert out(capsys)["totals"]["active_grants"] == 1
    assert (
        run(
            db,
            "access-deprovision",
            "--staff-id",
            str(attorney["id"]),
            "--reason",
            "Leaving",
            "--on",
            "2026-02-01",
        )
        == 0
    )
    assert out(capsys)["revoked"] == 1
