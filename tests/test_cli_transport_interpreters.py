"""transport interpreters CLI flow: transport, lone working, agency interpreters, waste."""

import json

import pytest

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Sue Park", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_transport_interpreters_cli_flow(tmp_path, capsys):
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

    # Transport: batch, issue, resolve, report.
    assert (
        run(
            db,
            "transport-batch-add",
            "--code",
            "BUS-1",
            "--face-value-cents",
            "2.50",
            "--quantity",
            "5",
            "--purchased-on",
            "2026-12-01",
            "--expires-on",
            "2027-03-31",
        )
        == 0
    )
    batch = out(capsys)
    assert (
        run(
            db,
            "transport-issue",
            "--batch-id",
            str(batch["id"]),
            "--person-id",
            str(person["id"]),
            "--issued-by-staff-id",
            str(attorney["id"]),
            "--issued-on",
            "2026-12-02",
            "--reason",
            "court",
        )
        == 0
    )
    voucher = out(capsys)
    assert (
        run(
            db,
            "transport-resolve",
            str(voucher["id"]),
            "--outcome",
            "redeemed",
            "--on",
            "2026-12-03",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-transport", "--as-of", "2026-12-04") == 0
    report = out(capsys)
    assert report["totals"]["redeemed"] == 1
    assert run(db, "transport-expire-sweep", "--as-of", "2026-12-04") == 0
    assert out(capsys)["expired"] == 0

    # Lone working: plan, start, check in, complete, report.
    assert (
        run(
            db,
            "lone-work-plan",
            "--staff-id",
            str(attorney["id"]),
            "--buddy-staff-id",
            str(supervisor["id"]),
            "--kind",
            "home_visit",
            "--location-detail",
            "client home",
            "--starts-at",
            "2026-12-02T09:00:00+00:00",
            "--expected-back-at",
            "2026-12-02T12:00:00+00:00",
            "--max-session-hours",
            "16",
        )
        == 0
    )
    session = out(capsys)
    assert run(db, "lone-work-start", str(session["id"]), "--at", "2026-12-02T09:00:00+00:00") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "lone-work-checkin",
            str(session["id"]),
            "--at",
            "2026-12-02T11:00:00+00:00",
            "--expected-back-at",
            "2026-12-02T13:00:00+00:00",
            "--max-session-hours",
            "16",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "lone-work-complete", str(session["id"]), "--at", "2026-12-02T12:30:00+00:00") == 0
    )
    capsys.readouterr()
    assert run(db, "report-lone-work", "--as-of", "2026-12-02T14:00:00+00:00") == 0
    assert out(capsys)["totals"]["completed"] == 1

    # Agency interpreters: agency, request, confirm, complete, report.
    assert (
        run(
            db,
            "agency-add",
            "--code",
            "LINGUA",
            "--name",
            "Lingua",
            "--languages",
            "ar,ur",
            "--modes",
            "in_person,phone",
            "--hourly-rate-cents",
            "60",
        )
        == 0
    )
    agency = out(capsys)
    assert (
        run(
            db,
            "agency-booking-request",
            "--agency-id",
            str(agency["id"]),
            "--language",
            "ar",
            "--requested-by-staff-id",
            str(attorney["id"]),
            "--person-id",
            str(person["id"]),
            "--starts-at",
            "2026-12-05T10:00:00+00:00",
            "--ends-at",
            "2026-12-05T11:00:00+00:00",
            "--max-booking-hours",
            "12",
        )
        == 0
    )
    booking = out(capsys)
    assert booking["cost_cents"] == 6000
    assert (
        run(
            db,
            "agency-booking-confirm",
            str(booking["id"]),
            "--interpreter-name",
            "Layla Haddad",
            "--confirmation-ref",
            "REF-1",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "agency-booking-resolve",
            str(booking["id"]),
            "--outcome",
            "completed",
            "--at",
            "2026-12-05T11:05:00+00:00",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-agency-interpreters", "--as-of", "2026-12-06T09:00:00+00:00") == 0
    assert out(capsys)["totals"]["completed_cost_cents"] == 6000

    # Confidential waste: bin, fill, schedule, collect, report.
    assert (
        run(
            db,
            "waste-bin-add",
            "--code",
            "CW-1",
            "--location-detail",
            "office",
            "--capacity-litres",
            "120",
        )
        == 0
    )
    waste_bin = out(capsys)
    assert run(db, "waste-bin-fill", str(waste_bin["id"]), "--fill-percent", "95") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "waste-collection-schedule",
            "--bin-id",
            str(waste_bin["id"]),
            "--scheduled-on",
            "2026-12-08",
        )
        == 0
    )
    collection = out(capsys)
    assert (
        run(
            db,
            "waste-collection-record",
            str(collection["id"]),
            "--outcome",
            "collected",
            "--witnessed-by-staff-id",
            str(supervisor["id"]),
            "--certificate-ref",
            "CERT-1",
            "--weight-grams",
            "12000",
            "--on",
            "2026-12-08",
        )
        == 0
    )
    capsys.readouterr()
    with pytest.raises(SystemExit) as missing:
        run(db, "report-waste", "--as-of", "2026-12-09")
    assert missing.value.code == 2
    assert "--full-percent" in capsys.readouterr().err
    assert run(db, "report-waste", "--as-of", "2026-12-09", "--full-percent", "90") == 0
    assert out(capsys)["totals"]["total_weight_grams"] == 12000

    # Lists and health carry the new subsystems.
    for command in (
        "transport-batch-list",
        "transport-voucher-list",
        "lone-work-list",
        "agency-list",
        "agency-booking-list",
        "waste-bin-list",
        "waste-collection-list",
    ):
        assert run(db, command) == 0, command
        capsys.readouterr()
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 44
    assert health["counts"]["transport_vouchers"] == 1
    assert health["counts"]["waste_collections"] == 1
