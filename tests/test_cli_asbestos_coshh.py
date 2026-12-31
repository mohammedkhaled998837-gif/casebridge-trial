"""asbestos coshh CLI flow: asbestos, COSHH, lost property, Gift Aid."""

import json

from casebridge.cli import main


def run(db, *argv):
    return main(
        ["--db", str(db), "--actor", "Ana Ruiz", "--country", "United Kingdom", "--json", *argv]
    )


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_asbestos_coshh_cli_flow(tmp_path, capsys, desk_on):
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

    # Asbestos: register damaged, inspect, remedy, report.
    assert run(db, "asbestos-material-add", "--code", "ASB-1", "--condition", "damaged") == 0
    material = out(capsys)
    assert material["status"] == "action_required"
    assert (
        run(
            db,
            "asbestos-inspection",
            str(material["id"]),
            "--inspected-by-staff-id",
            staff,
            "--condition-found",
            "good",
            "--inspected-on",
            "2026-02-01",
            "--remedied",
        )
        == 0
    )
    assert out(capsys)["material_status"] == "in_situ"
    assert run(db, "report-asbestos", "--as-of", "2026-02-02") == 0
    assert out(capsys)["totals"]["action_required"] == 0

    # COSHH: register, quarantine, remedy, stock move.
    assert run(db, "chemical-add", "--code", "CH-1", "--containers", "3") == 0
    chemical = out(capsys)
    assert (
        run(
            db,
            "chemical-assessment",
            str(chemical["id"]),
            "--assessed-by-staff-id",
            staff,
            "--assessed-on",
            "2026-01-05",
            "--action-detail",
            "Locked cabinet",
        )
        == 0
    )
    assert out(capsys)["chemical_status"] == "quarantined"
    assert (
        run(
            db,
            "chemical-assessment",
            str(chemical["id"]),
            "--assessed-by-staff-id",
            staff,
            "--controls-in-place",
            "--assessed-on",
            "2026-01-20",
        )
        == 0
    )
    capsys.readouterr()
    assert (
        run(
            db,
            "chemical-stock-move",
            str(chemical["id"]),
            "--moved-by-staff-id",
            staff,
            "--delta-containers",
            "-1",
            "--reason",
            "Cleaning",
        )
        == 0
    )
    assert out(capsys)["containers"] == 2
    assert run(db, "report-coshh", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["quarantined"] == 0

    # Lost property: register and return.
    assert (
        run(
            db,
            "lost-property-add",
            "--reference",
            "LP-1",
            "--found-by-staff-id",
            staff,
            "--category",
            "clothing",
            "--found-on",
            "2026-01-01",
        )
        == 0
    )
    item = out(capsys)
    assert (
        run(
            db,
            "lost-property-return",
            str(item["id"]),
            "--owner-detail",
            "Sam Lee",
            "--identity-checked",
            "--returned-on",
            "2026-01-10",
        )
        == 0
    )
    assert out(capsys)["status"] == "returned"
    assert run(db, "report-lost-property", "--as-of", "2026-02-01") == 0
    assert out(capsys)["totals"]["returned"] == 1

    # Gift Aid: donor, declared gift, claim, submit, pay.
    assert run(db, "donor-add", "--name", "Pat Green") == 0
    donor = out(capsys)
    assert (
        run(
            db,
            "donation-record",
            "--amount-cents",
            "100",
            "--received-on",
            "2026-01-10",
            "--donor-id",
            str(donor["id"]),
            "--gift-aid-declared",
        )
        == 0
    )
    capsys.readouterr()
    desk_on("2026-01-31")
    assert (
        run(
            db,
            "gift-aid-claim-create",
            "--reference",
            "GA-1",
            "--period-start",
            "2026-01-01",
            "--period-end",
            "2026-01-31",
        )
        == 0
    )
    claim = out(capsys)
    assert claim["reclaim_total_cents"] == 2500
    desk_on("2026-04-30")
    assert run(db, "gift-aid-claim-submit", str(claim["id"]), "--submitted-on", "2026-02-01") == 0
    capsys.readouterr()
    assert (
        run(
            db,
            "gift-aid-claim-payment",
            str(claim["id"]),
            "--paid-cents",
            "25",
            "--paid-on",
            "2026-02-15",
        )
        == 0
    )
    assert out(capsys)["status"] == "paid"
    assert run(db, "report-gift-aid", "--as-of", "2026-03-01") == 0
    assert out(capsys)["totals"]["reclaim_paid_cents"] == 2500

    # Health carries asbestos coshh counts and schema 25.
    assert run(db, "health") == 0
    health = out(capsys)
    assert health["schema_version"] == 51
    assert health["gift_aid_awaiting_payment"] == 0
    assert health["lost_property_stored"] == 0
