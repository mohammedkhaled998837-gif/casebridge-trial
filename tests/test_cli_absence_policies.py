"""absence policies CLI flow: absence, correspondence, policies, procurement."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_absence_policies_cli_flow(tmp_path, capsys):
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

    # Absence: request, decide with cover, handover, report.
    assert (
        run(
            db,
            "absence-request",
            "--staff-id",
            str(attorney["id"]),
            "--starts-on",
            "2026-03-02",
            "--ends-on",
            "2026-03-04",
            "--cover-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    absence = out(capsys)
    assert (
        run(
            db,
            "absence-decide",
            str(absence["id"]),
            "--decision",
            "approved",
            "--approver-staff-id",
            str(supervisor["id"]),
            "--cover-required-days",
            "5",
            "--on",
            "2026-02-20",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "handover-add",
            "--absence-id",
            str(absence["id"]),
            "--title",
            "Check diary",
            "--due-on",
            "2026-03-03",
        )
        == 0
    )
    item = out(capsys)
    assert (
        run(
            db,
            "handover-resolve",
            str(item["id"]),
            "--status",
            "done",
            "--evidence",
            "Briefed cover",
            "--on",
            "2026-03-03",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "absence-list", "--status", "approved", "--as-of", "2026-03-03") == 0
    assert out(capsys)[0]["phase"] == "current"
    assert run(db, "report-absence", "--as-of", "2026-03-03") == 0
    assert out(capsys)["totals"]["currently_absent"] == 1
    assert (
        run(
            db,
            "absence-transition",
            str(absence["id"]),
            "--status",
            "completed",
            "--on",
            "2026-03-05",
        )
        == 0
    )
    capsys.readouterr()

    # Correspondence: log, assign, respond, report.
    assert (
        run(
            db,
            "correspondence-add",
            "--direction",
            "inbound",
            "--counterparty",
            "City Housing Office",
            "--subject",
            "Repair letter",
            "--item-on",
            "2026-02-01",
            "--reference",
            "CHO-1",
            "--response-due-on",
            "2026-02-08",
        )
        == 0
    )
    corr = out(capsys)
    assert (
        run(
            db, "correspondence-assign", str(corr["id"]), "--assigned-staff-id", str(attorney["id"])
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "correspondence-transition",
            str(corr["id"]),
            "--status",
            "responded",
            "--on",
            "2026-02-06",
            "--response-note",
            "Replied",
        )
        == 0
    )
    assert out(capsys)["response_days"] == 5
    assert run(db, "correspondence-list", "--direction", "inbound") == 0
    assert len(out(capsys)) == 1
    assert run(db, "report-correspondence", "--as-of", "2026-02-10") == 0
    assert out(capsys)["median_inbound_response_days"] == 5

    # Policies: draft, submit, approve, acknowledge, review, report.
    assert (
        run(
            db,
            "policy-add",
            "--code",
            "OPS-01",
            "--title",
            "File handling",
            "--owner-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    policy = out(capsys)
    assert run(db, "policy-submit", str(policy["id"])) == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "policy-approve",
            str(policy["id"]),
            "--approved-by-staff-id",
            str(supervisor["id"]),
            "--effective-on",
            "2026-02-01",
            "--review-due-on",
            "2027-02-01",
            "--on",
            "2026-01-20",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "policy-acknowledge",
            str(policy["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--on",
            "2026-02-02",
        )
        == 0
    )
    assert out(capsys)["acknowledgement_pct"] == 50.0
    assert run(db, "policy-list", "--status", "active") == 0
    assert len(out(capsys)) == 1
    assert (
        run(
            db,
            "policy-review",
            str(policy["id"]),
            "--review-due-on",
            "2028-02-01",
            "--on",
            "2027-01-15",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-policies", "--as-of", "2027-02-01") == 0
    assert out(capsys)["totals"]["active"] == 1
    assert run(db, "policy-retire", str(policy["id"]), "--reason", "Replaced") == 0
    capsys.readouterr()

    # Procurement: supplier, contract, order, invoice, pay, report.
    assert (
        run(db, "supplier-add", "--name", "City Interpreters Ltd", "--category", "interpreters")
        == 0
    )
    supplier = out(capsys)
    assert (
        run(
            db,
            "contract-add",
            "--supplier-id",
            str(supplier["id"]),
            "--title",
            "Framework",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-12-31",
            "--notice-days",
            "90",
            "--annual-value-cents",
            "12000",
            "--auto-renew",
        )
        == 0
    )
    contract = out(capsys)
    assert contract["notice_deadline_on"] == "2026-10-02"
    assert (
        run(
            db,
            "contract-transition",
            str(contract["id"]),
            "--status",
            "active",
            "--on",
            "2026-01-01",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "contract-list", "--status", "active") == 0
    assert len(out(capsys)) == 1
    assert (
        run(
            db,
            "purchase-order-add",
            "--supplier-id",
            str(supplier["id"]),
            "--title",
            "March interpreting",
            "--amount-cents",
            "1000",
            "--requested-by-staff-id",
            str(attorney["id"]),
            "--category",
            "interpreters",
            "--contract-id",
            str(contract["id"]),
        )
        == 0
    )
    order = out(capsys)
    assert (
        run(
            db,
            "purchase-order-approve",
            str(order["id"]),
            "--approved-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-03-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "purchase-order-transition",
            str(order["id"]),
            "--status",
            "received",
            "--on",
            "2026-03-20",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "purchase-order-list") == 0
    assert len(out(capsys)) == 1
    assert (
        run(
            db,
            "invoice-add",
            "--purchase-order-id",
            str(order["id"]),
            "--invoice-ref",
            "INV-1",
            "--amount-cents",
            "600",
            "--received-on",
            "2026-03-10",
            "--due-on",
            "2026-04-09",
        )
        == 0
    )
    invoice = out(capsys)
    assert (
        run(
            db,
            "invoice-transition",
            str(invoice["id"]),
            "--status",
            "approved",
            "--approved-by-staff-id",
            str(supervisor["id"]),
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "invoice-transition", str(invoice["id"]), "--status", "paid", "--on", "2026-04-01")
        == 0
    )
    capsys.readouterr()
    assert run(db, "invoice-list", "--status", "paid") == 0
    assert len(out(capsys)) == 1
    assert run(db, "supplier-list", "--status", "active") == 0
    assert out(capsys)[0]["paid_cents"] == 60000
    assert run(db, "report-procurement", "--as-of", "2026-04-02") == 0
    assert out(capsys)["totals"]["paid_cents"] == 60000
    assert run(db, "supplier-transition", str(supplier["id"]), "--status", "paused") == 0
    capsys.readouterr()
