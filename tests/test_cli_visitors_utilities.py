"""visitors utilities CLI flow: visitors, post room, first aid, utilities."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_visitors_utilities_cli_flow(tmp_path, capsys):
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
            "en,es",
            "--capacity",
            "20",
        )
        == 0
    )
    attorney = out(capsys)
    staff = str(attorney["id"])

    # Visitors: sign in, rollcall report, sign out.
    assert (
        run(
            db,
            "visitor-sign-in",
            "--host-staff-id",
            staff,
            "--visitor-name",
            "Jo Visitor",
            "--badge-code",
            "B1",
            "--signed-in-at",
            "2026-12-26T09:00:00+00:00",
            "--expected-out-at",
            "2026-12-26T10:00:00+00:00",
        )
        == 0
    )
    visit = out(capsys)
    assert visit["status"] == "on_site"
    assert run(db, "report-visitors", "--as-of", "2026-12-26T11:00:00+00:00") == 0
    report = out(capsys)
    assert report["totals"]["overstayed"] == 1
    assert "Jo Visitor" not in json.dumps(report)
    assert run(db, "visitor-sign-out", str(visit["id"]), "--at", "2026-12-26T11:05:00+00:00") == 0
    capsys.readouterr()

    # Post room: top up, prepare franked, send, deliver, report.
    assert (
        run(
            db,
            "franking-top-up",
            "--topped-up-by-staff-id",
            staff,
            "--amount-cents",
            "10",
            "--topped-up-on",
            "2026-12-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "mail-prepare",
            "--code",
            "M1",
            "--prepared-by-staff-id",
            staff,
            "--service",
            "franked",
            "--postage-cents",
            "1.50",
            "--expected-delivery-on",
            "2026-12-05",
        )
        == 0
    )
    dispatch = out(capsys)
    assert (
        run(db, "mail-send", str(dispatch["id"]), "--sent-by-staff-id", staff, "--on", "2026-12-02")
        == 0
    )
    capsys.readouterr()
    assert (
        run(db, "mail-outcome", str(dispatch["id"]), "--outcome", "delivered", "--on", "2026-12-04")
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-post", "--as-of", "2026-12-06") == 0
    report = out(capsys)
    assert report["franking_balance_cents"] == 850
    assert report["totals"]["delivered"] == 1

    # First aid: add, check pass, use, restock check, report.
    assert run(db, "first-aid-add", "--code", "KIT-1") == 0
    kit = out(capsys)
    assert (
        run(
            db,
            "first-aid-check",
            str(kit["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--checked-on",
            "2026-12-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "first-aid-use",
            str(kit["id"]),
            "--reported-by-staff-id",
            staff,
            "--used-on",
            "2026-12-02",
        )
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-first-aid", "--as-of", "2026-12-03") == 0
    report = out(capsys)
    assert report["totals"]["restock_required"] == 1
    assert (
        run(
            db,
            "first-aid-check",
            str(kit["id"]),
            "--checked-by-staff-id",
            staff,
            "--outcome",
            "pass",
            "--checked-on",
            "2026-12-03",
            "--restocked",
        )
        == 0
    )
    capsys.readouterr()

    # Utilities: meter, readings, bill, pay, report.
    assert (
        run(
            db,
            "meter-add",
            "--code",
            "ELEC-1",
            "--tariff-cents-per-unit",
            "25",
            "--standing-charge-cents-per-day",
            "50",
        )
        == 0
    )
    meter = out(capsys)
    assert (
        run(
            db,
            "meter-reading",
            str(meter["id"]),
            "--recorded-by-staff-id",
            staff,
            "--reading-value",
            "1000",
            "--read-on",
            "2026-11-01",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "meter-reading",
            str(meter["id"]),
            "--recorded-by-staff-id",
            staff,
            "--reading-value",
            "1200",
            "--read-on",
            "2026-12-01",
        )
        == 0
    )
    reading = out(capsys)
    assert reading["usage_since_previous"] == 200
    assert (
        run(
            db,
            "utility-bill-add",
            str(meter["id"]),
            "--period-start",
            "2026-11-01",
            "--period-end",
            "2026-11-30",
            "--billed-units",
            "200",
            "--billed-cost-cents",
            "70",
            "--due-on",
            "2026-12-15",
        )
        == 0
    )
    bill = out(capsys)
    assert bill["variance_cents"] == 500
    assert (
        run(db, "utility-bill-outcome", str(bill["id"]), "--outcome", "paid", "--on", "2026-12-10")
        == 0
    )
    capsys.readouterr()
    assert run(db, "report-utilities", "--as-of", "2026-12-20") == 0
    report = out(capsys)
    assert report["totals"]["bills"] == 1
    assert report["meters"][0]["usage_between_actuals"] == 200

    # Health carries the visitors utilities counts at schema v21.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["franking_balance_cents"] == 850
    assert health["first_aid_ready"] == 1
    assert health["utility_active_meters"] == 1
