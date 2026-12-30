"""cpd assets CLI flow: CPD, assets, data protection, insurance."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_cpd_assets_cli_flow(tmp_path, capsys):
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

    # CPD: requirement, activity, verification, report.
    assert (
        run(
            db,
            "cpd-requirement-add",
            "--role",
            "attorney",
            "--title",
            "2026 attorney CPD",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-12-31",
            "--required-minutes",
            "300",
        )
        == 0
    )
    requirement = out(capsys)
    assert (
        run(
            db,
            "cpd-activity-log",
            "--staff-id",
            str(attorney["id"]),
            "--title",
            "Housing seminar",
            "--occurred-on",
            "2026-03-10",
            "--minutes",
            "300",
            "--evidence-ref",
            "cert-1",
            "--requirement-id",
            str(requirement["id"]),
        )
        == 0
    )
    activity = out(capsys)
    assert (
        run(
            db,
            "cpd-activity-decide",
            str(activity["id"]),
            "--decision",
            "verified",
            "--verified-by-staff-id",
            str(supervisor["id"]),
            "--on",
            "2026-03-12",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-cpd", "--as-of", "2026-06-01") == 0
    assert out(capsys)["totals"]["staff_met"] == 1

    # Assets: register, assign, stocktake, report.
    assert (
        run(
            db,
            "asset-add",
            "--tag",
            "LT-001",
            "--name",
            "Intake laptop",
            "--category",
            "laptop",
            "--service-due-on",
            "2026-07-05",
        )
        == 0
    )
    asset = out(capsys)
    assert (
        run(
            db,
            "asset-assign",
            str(asset["id"]),
            "--staff-id",
            str(attorney["id"]),
            "--on",
            "2026-01-10",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "asset-audit-create",
            "--title",
            "Spring stocktake",
            "--lead-staff-id",
            str(supervisor["id"]),
            "--started-on",
            "2026-03-01",
            "--due-on",
            "2026-03-15",
        )
        == 0
    )
    audit = out(capsys)
    item_id = audit["items"][0]["id"]
    assert run(db, "asset-audit-check", str(item_id), "--result", "seen", "--on", "2026-03-10") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "asset-audit-resolve",
            str(audit["id"]),
            "--status",
            "completed",
            "--on",
            "2026-03-12",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-assets", "--as-of", "2026-07-10") == 0
    assert out(capsys)["totals"]["service_overdue"] == 1

    # Data protection: request lifecycle and a breach.
    assert (
        run(
            db,
            "data-request-add",
            "--kind",
            "access",
            "--requester-name",
            "Sam Lee",
            "--received-on",
            "2026-01-05",
            "--assigned-staff-id",
            str(attorney["id"]),
        )
        == 0
    )
    request = out(capsys)
    assert request["due_on"] == "2026-02-04"
    assert (
        run(
            db,
            "data-request-verify-identity",
            str(request["id"]),
            "--method",
            "Passport seen",
            "--on",
            "2026-01-08",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "data-request-transition",
            str(request["id"]),
            "--status",
            "completed",
            "--on",
            "2026-01-20",
            "--outcome-note",
            "Records sent",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "data-breach-add",
            "--summary",
            "Email sent to wrong recipient",
            "--discovered-on",
            "2026-02-01",
            "--severity",
            "high",
            "--affected-count",
            "1",
        )
        == 0
    )
    breach = out(capsys)
    assert breach["regulator_due_on"] == "2026-02-04"
    assert run(db, "data-breach-list", "--as-of", "2026-02-10") == 0
    listed = out(capsys)
    assert "summary" not in listed[0]
    assert run(db, "report-data-protection", "--as-of", "2026-02-10") == 0
    assert out(capsys)["totals"]["regulator_overdue"] == 1

    # Insurance: policy, activation, claim, report; refusal exits 1.
    assert (
        run(
            db,
            "insurance-policy-add",
            "--insurer",
            "Harbor Mutual",
            "--policy-ref",
            "PI-2026",
            "--cover-type",
            "professional_indemnity",
            "--starts-on",
            "2026-01-01",
            "--ends-on",
            "2026-12-31",
            "--premium-cents",
            "2400",
            "--excess-cents",
            "500",
        )
        == 0
    )
    policy = out(capsys)
    assert (
        run(
            db,
            "insurance-policy-transition",
            str(policy["id"]),
            "--status",
            "active",
            "--on",
            "2026-01-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "insurance-claim-add",
            "--policy-id",
            str(policy["id"]),
            "--claim-ref",
            "CL-1",
            "--title",
            "Missed filing allegation",
            "--incident-on",
            "2026-03-01",
            "--reported-on",
            "2026-03-05",
            "--amount-claimed-cents",
            "400",
        )
        == 0
    )
    claim = out(capsys)
    assert claim["below_excess"] is True
    assert run(db, "report-insurance", "--as-of", "2026-06-01") == 0
    report = out(capsys)
    assert report["totals"]["open_claims"] == 1
    assert "public_liability" in report["coverage_gaps"]
    # Domain refusal: duplicate asset tag exits 1 with a stable code.
    assert run(db, "asset-add", "--tag", "LT-001", "--name", "Duplicate") == 1
    capsys.readouterr()
