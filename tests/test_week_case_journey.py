"""One case over a full week, registration to final account.

Hand totals, worked before running (cents):
- Screening limit, household 3: 180000 + 65000 x 2 = 310000.
  Income 210000, changed to 220000 mid-week: within both times.
- Persons 3 (Sam, Youssef, then Mona after the corrected import),
  intakes 2, matters 1. Corrected re-imports add nobody twice.
- Disbursement 12000 approved and paid; partial recovery 5000;
  outstanding 12000 - 5000 = 7000. Client expense claim 4000 paid.
- Final account: committed 12000, recovered 5000, outstanding 7000,
  client expense paid 4000, awaiting decision 0.
"""

import json
from pathlib import Path

from casebridge import intakes
from casebridge.cli import main
from casebridge.store import Store

EXAMPLES = Path(__file__).parent.parent / "examples" / "workday"
ACTOR = "Ana Ruiz"


def run(db: str, capsys, *args: str) -> tuple[int, str]:
    code = main(["--db", db, "--actor", ACTOR, "--country", "United Kingdom", *args])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def run_json(db: str, capsys, *args: str) -> tuple[int, dict]:
    code = main(["--db", db, "--json", "--actor", ACTOR, "--country", "United Kingdom", *args])
    return code, json.loads(capsys.readouterr().out)


def test_one_case_week_registration_to_final_account(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    choices = tmp_path / "clinic-choices.json"
    choices.write_text((EXAMPLES / "clinic-choices.json").read_text(encoding="utf-8"))

    # Day 1 (2026-01-05): registration from ordinary files with errors.
    code, out = run(db, capsys, "init")
    assert code == 0 and "status=ready" in out
    code, out = run(db, capsys, "csv-import", "staff", str(EXAMPLES / "staff.csv"))
    assert code == 0 and "imported=2" in out
    code, out = run(db, capsys, "csv-import", "persons", str(EXAMPLES / "persons.csv"))
    assert code == 1 and "imported=2" in out and "failed=2" in out
    fixed_persons = tmp_path / "persons-fixed.csv"
    # Plain 1500 in the file is 1500.00 whole units (stored 150000).
    fixed_text = (
        (EXAMPLES / "persons.csv")
        .read_text(encoding="utf-8")
        .replace("Mona Ali,ar,,1500", "Mona Ali,ar,2,1500")
    )
    assert "Mona Ali,ar,2,1500" in fixed_text  # the fix really changed the file
    fixed_persons.write_text(fixed_text, encoding="utf-8")
    code, out = run(db, capsys, "csv-import", "persons", str(fixed_persons))
    assert code == 1 and "imported=1" in out and "failed=3" in out
    code, out = run(db, capsys, "csv-import", "intakes", str(EXAMPLES / "intakes.csv"))
    assert code == 1 and "imported=1" in out and "failed=2" in out
    fixed_intakes = tmp_path / "intakes-fixed.csv"
    fixed_intakes.write_text(
        (EXAMPLES / "intakes.csv").read_text(encoding="utf-8").replace("05/01/2026", "2026-01-05"),
        encoding="utf-8",
    )
    code, out = run(db, capsys, "csv-import", "intakes", str(fixed_intakes))
    assert code == 1 and "imported=1" in out and "failed=2" in out
    # Conflict first: Sam's intake (id 2, adverse Harbor Properties)
    # screens clear against everyone registered so far.
    code, screened = run_json(
        db, capsys, "intake-screen", "2", "--screener-id", "1", "--choices-file", str(choices)
    )
    assert code == 0
    assert screened["conflict_status"] == "clear"
    assert screened["eligibility"] == "within"
    assert screened["eligibility_detail"]["limit_cents"] == 310_000

    # Day 2 (2026-01-06): income corrected; stale screening must not
    # be accepted, re-screen, then accept and open the matter.
    store = Store(db)
    intakes.update_person(store, ACTOR, 1, monthly_income_cents=220_000)
    store.close()
    code, out = run(
        db, capsys, "intake-accept", "2", "--title", "Lee housing", "--opened-on", "2026-01-06"
    )
    assert code != 0 and "screen it before accepting" in out
    code, screened = run_json(
        db, capsys, "intake-screen", "2", "--screener-id", "1", "--choices-file", str(choices)
    )
    assert code == 0 and screened["eligibility"] == "within"
    assert screened["conflict_status"] == "clear"
    code, matter = run_json(
        db,
        capsys,
        "intake-accept",
        "2",
        "--title",
        "Lee housing",
        "--opened-on",
        "2026-01-06",
        "--lead-staff-id",
        "1",
    )
    assert code == 0 and matter["status"] == "open" and matter["id"] == 1

    # Day 3 (2026-01-07): deadline, document, appointment booked then
    # cancelled, replacement booked.
    code, out = run(
        db,
        capsys,
        "deadline-add",
        "--matter-id",
        "1",
        "--title",
        "Reply to eviction notice",
        "--kind",
        "filing",
        "--due-on",
        "2026-01-20",
        "--owner-id",
        "1",
    )
    assert code == 0 and "status=pending" in out
    code, _ = run(db, capsys, "document-receive", "1", "--received-on", "2026-01-07")
    assert code == 0
    code, out = run(db, capsys, "document-verify", "1", "--verified-by", "1")
    assert code == 0 and "status=verified" in out
    code, appt = run_json(
        db,
        capsys,
        "appointment-book",
        "--person-id",
        "1",
        "--staff-id",
        "1",
        "--matter-id",
        "1",
        "--starts-at",
        "2026-01-08T10:00:00+02:00",
        "--ends-at",
        "2026-01-08T11:00:00+02:00",
        "--purpose",
        "Housing session",
        "--max-appointment-hours",
        "4",
    )
    assert code == 0
    code, out = run(db, capsys, "appointment-resolve", str(appt["id"]), "--outcome", "cancelled")
    assert code == 0 and "cancelled" in out
    code, appt2 = run_json(
        db,
        capsys,
        "appointment-book",
        "--person-id",
        "1",
        "--staff-id",
        "1",
        "--matter-id",
        "1",
        "--starts-at",
        "2026-01-09T10:00:00+02:00",
        "--ends-at",
        "2026-01-09T11:00:00+02:00",
        "--purpose",
        "Housing session",
        "--max-appointment-hours",
        "4",
    )
    assert code == 0 and appt2["id"] != appt["id"]

    # Day 4 (2026-01-08): disbursement requested; Day 5 approved and
    # paid by a second staff member; partial recovery same day.
    code, item = run_json(
        db,
        capsys,
        "disbursement-request",
        "--matter-id",
        "1",
        "--description",
        "Court filing fee",
        "--amount-cents",
        "120",
        "--requested-by-staff-id",
        "1",
        "--category",
        "court_fee",
        "--incurred-on",
        "2026-01-08",
        "--recovery-due-on",
        "2026-02-01",
    )
    assert code == 0 and item["status"] == "requested"
    code, decided = run_json(
        db,
        capsys,
        "disbursement-decide",
        "--choices-file",
        str(choices),
        str(item["id"]),
        "--decision",
        "approved",
        "--decided-by-staff-id",
        "2",
        "--on",
        "2026-01-09",
    )
    assert code == 0 and decided["status"] == "approved"
    code, paid = run_json(db, capsys, "disbursement-pay", str(item["id"]), "--on", "2026-01-09")
    assert code == 0 and paid["status"] == "paid" and paid["outstanding_cents"] == 12_000
    code, part = run_json(
        db,
        capsys,
        "disbursement-recovery",
        str(item["id"]),
        "--amount-cents",
        "50",
        "--on",
        "2026-01-10",
    )
    assert code == 0 and part["outstanding_cents"] == 7_000

    # Day 6 (2026-01-10): client expense claim paid; corrected files
    # re-imported whole add nobody and no second intake.
    code, claim = run_json(
        db,
        capsys,
        "expense-claim-submit",
        "--choices-file",
        str(choices),
        "--person-id",
        "1",
        "--matter-id",
        "1",
        "--description",
        "Train fare",
        "--amount-cents",
        "40",
        "--expense-on",
        "2026-01-10",
        "--receipt-ref",
        "TKT-7",
    )
    assert code == 0
    code, decided = run_json(
        db,
        capsys,
        "expense-claim-decide",
        "--choices-file",
        str(choices),
        str(claim["id"]),
        "--decision",
        "approved",
        "--decided-by-staff-id",
        "2",
        "--on",
        "2026-01-10",
    )
    assert code == 0 and decided["status"] == "approved"
    code, claim_paid = run_json(
        db, capsys, "expense-claim-pay", str(claim["id"]), "--on", "2026-01-10"
    )
    assert code == 0 and claim_paid["status"] == "paid"
    code, out = run(db, capsys, "csv-import", "persons", str(fixed_persons))
    assert code == 2 and "already applied" in out and "file_id=" in out
    code, out = run(db, capsys, "csv-export", "persons", str(tmp_path / "persons-out.csv"))
    assert code == 0 and "rows=3" in out
    code, out = run(db, capsys, "intake-list")
    assert code == 0 and out.count("summary=") == 2

    # Day 7 (2026-01-11): final account against hand totals, deadline
    # done, matter closed, backup restored with the same account.
    code, costs = run_json(db, capsys, "matter-costs", "--matter-id", "1", "--as-of", "2026-01-11")
    assert code == 0
    totals = costs["totals"]
    assert totals["committed_cents"] == 12_000
    assert totals["recovered_cents"] == 5_000
    assert totals["outstanding_cents"] == 7_000
    assert totals["awaiting_decision_cents"] == 0
    assert totals["client_expense_paid_cents"] == 4_000
    code, out = run(db, capsys, "deadline-resolve", "1", "--outcome", "done", "--on", "2026-01-11")
    assert code == 0
    code, out = run(
        db,
        capsys,
        "matter-close",
        "1",
        "--closed-on",
        "2026-01-11",
        "--reason",
        "Settled",
        "--force-reason",
        "Remaining checklist waived by supervisor",
    )
    assert code == 0 and "closed" in out
    code, out = run(db, capsys, "report-summary", "--today", "2026-01-11")
    assert code == 0 and "matters_by_status: closed=1" in out
    backup = tmp_path / "backup.json"
    code, out = run(db, capsys, "export", str(backup))
    assert code == 0 and "persons=3" in out
    restored = str(tmp_path / "restored.db")
    code, _ = run(restored, capsys, "init")
    assert code == 0
    code, out = run(restored, capsys, "import", str(backup))
    assert code == 0 and "total_rows=" in out
    code, costs = run_json(
        restored, capsys, "matter-costs", "--matter-id", "1", "--as-of", "2026-01-11"
    )
    assert code == 0
    assert costs["totals"]["outstanding_cents"] == 7_000
    assert costs["totals"]["client_expense_paid_cents"] == 4_000
