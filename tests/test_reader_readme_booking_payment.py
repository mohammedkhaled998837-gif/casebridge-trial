"""README workday booking and payment, hand totals first.

One appointment is booked for 2026-01-07 10:00-11:00 (+02:00), so
exactly one scheduled appointment exists. A court filing fee entered
as plain 75 is 75.00 whole units = 7500 minor units; approved by the
second staff member (never the requester) and paid the same day, the
disbursement report must show disbursements=1, committed=7500,
paid=7500 and outstanding=7500 (paid out, nothing recovered yet).
"""

import json
from pathlib import Path

from casebridge.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples" / "workday"


def run(db, capsys, actor, *args):
    code = main(["--db", db, "--actor", actor, "--country", "United Kingdom", *args])
    return code, capsys.readouterr().out


def test_readme_day_booking_and_payment_totals(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    code, _ = run(db, capsys, "Ana Ruiz", "init")
    assert code == 0
    code, out = run(db, capsys, "Ana Ruiz", "csv-import", "staff", str(EXAMPLES / "staff.csv"))
    assert code == 0 and "imported=2" in out
    code, _ = run(
        db,
        capsys,
        "Ana Ruiz",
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
    assert code == 0
    code, _ = run(
        db,
        capsys,
        "Ana Ruiz",
        "intake-add",
        "--person-id",
        "1",
        "--issue",
        "housing",
        "--summary",
        "Eviction notice received",
        "--received-on",
        "2026-01-05",
        "--adverse",
        "Harbor Properties",
    )
    assert code == 0
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(
        (EXAMPLES / "clinic-choices.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    json.loads(choices.read_text(encoding="utf-8"))
    code, _ = run(
        db,
        capsys,
        "Ana Ruiz",
        "intake-screen",
        "1",
        "--screener-id",
        "1",
        "--choices-file",
        str(choices),
    )
    assert code == 0
    code, _ = run(
        db,
        capsys,
        "Ana Ruiz",
        "intake-accept",
        "1",
        "--title",
        "Lee housing matter",
        "--opened-on",
        "2026-01-06",
        "--lead-staff-id",
        "1",
    )
    assert code == 0
    code, out = run(
        db,
        capsys,
        "Ana Ruiz",
        "appointment-book",
        "--person-id",
        "1",
        "--staff-id",
        "1",
        "--matter-id",
        "1",
        "--starts-at",
        "2026-01-07T10:00:00+02:00",
        "--ends-at",
        "2026-01-07T11:00:00+02:00",
        "--purpose",
        "Housing advice session",
        "--max-appointment-hours",
        "4",
    )
    assert code == 0 and "status=scheduled" in out
    code, out = run(db, capsys, "Ana Ruiz", "appointment-list")
    assert code == 0 and out.count("status=scheduled") == 1

    code, out = run(
        db,
        capsys,
        "Ana Ruiz",
        "disbursement-request",
        "--matter-id",
        "1",
        "--description",
        "Court filing fee",
        "--amount-cents",
        "75",
        "--requested-by-staff-id",
        "1",
        "--category",
        "court_fee",
        "--incurred-on",
        "2026-01-06",
    )
    assert code == 0 and "amount_cents=7500" in out and "status=requested" in out
    code, out = run(
        db,
        capsys,
        "Omar Adel",
        "disbursement-decide",
        "1",
        "--decision",
        "approved",
        "--decided-by-staff-id",
        "2",
        "--on",
        "2026-01-06",
        "--choices-file",
        str(choices),
    )
    assert code == 0 and "status=approved" in out
    code, out = run(db, capsys, "Ana Ruiz", "disbursement-pay", "1", "--on", "2026-01-06")
    assert code == 0 and "status=paid" in out and "paid_on=2026-01-06" in out
    code, out = run(db, capsys, "Ana Ruiz", "report-disbursements", "--as-of", "2026-01-06")
    assert code == 0
    assert "disbursements=1" in out
    assert "committed_cents=7500" in out
    assert "paid_cents=7500" in out
    assert "outstanding_cents=7500" in out
