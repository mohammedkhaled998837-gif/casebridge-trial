"""Money case 8: an April recovery / write-off must not rewrite March.

Hand numbers: disbursements paid in March for 1000 and 500, so
150000 cents outstanding as of 2026-03-31. In April, 200 is
recovered on the first (2026-04-15) and the second is written
off (2026-04-16). March still reads paid 150000, recovered 0,
written off 0, outstanding 150000; April reads recovered 20000,
written off 50000, outstanding 80000 (800 whole units).
"""

from datetime import date

from casebridge import disbursements, transfer
from casebridge.store import Store
from tests.conftest import ACTOR, CHOICES, make_matter


def _paid_in_march(clinic, matter, amount_cents, description):
    store = clinic["store"]
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description=description,
        amount_cents=amount_cents,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-03-02",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-03-03",
    )
    return disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-03-04")


def _march_totals(store):
    return disbursements.disbursements_report(store, as_of="2026-03-31")["totals"]


def test_money_case8_april_movements_do_not_rewrite_march(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    first = _paid_in_march(clinic, matter, 100_000, "Court filing fee")
    second = _paid_in_march(clinic, matter, 50_000, "Expert report fee")

    march = _march_totals(store)
    assert march["paid_cents"] == 150_000
    assert march["recovered_cents"] == 0
    assert march["written_off_cents"] == 0
    assert march["outstanding_cents"] == 150_000

    disbursements.record_recovery(store, ACTOR, first["id"], amount_cents=20_000, on="2026-04-15")
    disbursements.write_off_disbursement(
        store,
        ACTOR,
        second["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        reason="Other party has no means",
        on="2026-04-16",
    )

    # March is the month that was reported; April money moves April.
    march = _march_totals(store)
    assert march["paid_cents"] == 150_000
    assert march["recovered_cents"] == 0
    assert march["written_off_cents"] == 0
    assert march["outstanding_cents"] == 150_000

    march_first = disbursements.disbursement_detail(
        store.conn, first["id"], as_of=date(2026, 3, 31)
    )
    assert march_first["status"] == "paid"
    assert march_first["recovered_cents"] == 0
    assert march_first["outstanding_cents"] == 100_000
    march_second = disbursements.disbursement_detail(
        store.conn, second["id"], as_of=date(2026, 3, 31)
    )
    assert march_second["status"] == "paid"
    assert march_second["written_off_cents"] == 0
    assert march_second["outstanding_cents"] == 50_000

    april = disbursements.disbursements_report(store, as_of="2026-04-30")["totals"]
    assert april["paid_cents"] == 150_000
    assert april["recovered_cents"] == 20_000
    assert april["written_off_cents"] == 50_000
    assert april["outstanding_cents"] == 80_000

    # The dated movements travel in the transfer bundle and a
    # restored clinic still reports March and April the same way.
    bundle = transfer.export_bundle(store)
    movements = bundle["tables"]["disbursement_movements"]
    assert [(row["kind"], row["amount_cents"], row["moved_on"]) for row in movements] == [
        ("recovery", 20_000, "2026-04-15"),
        ("written_off", 50_000, "2026-04-16"),
    ]
    restored = Store(tmp_path / "restored.db")
    try:
        transfer.import_bundle(restored, ACTOR, bundle)
        assert _march_totals(restored)["outstanding_cents"] == 150_000
        assert _march_totals(restored)["recovered_cents"] == 0
        assert _march_totals(restored)["written_off_cents"] == 0
        restored_april = disbursements.disbursements_report(restored, as_of="2026-04-30")["totals"]
        assert restored_april["outstanding_cents"] == 80_000
    finally:
        restored.close()


def test_money_case8_partial_recoveries_count_from_their_own_days(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paid = _paid_in_march(clinic, matter, 100_000, "Court filing fee")
    disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=10_000, on="2026-04-15")
    disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=25_000, on="2026-05-15")

    for as_of, recovered, outstanding in (
        ("2026-03-31", 0, 100_000),
        ("2026-04-30", 10_000, 90_000),
        ("2026-05-31", 35_000, 65_000),
    ):
        totals = disbursements.disbursements_report(store, as_of=as_of)["totals"]
        assert totals["recovered_cents"] == recovered, as_of
        assert totals["outstanding_cents"] == outstanding, as_of

    # Full recovery in June does not make May read recovered.
    disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=65_000, on="2026-06-15")
    may = disbursements.disbursement_detail(store.conn, paid["id"], as_of=date(2026, 5, 31))
    assert may["status"] == "paid"
    assert may["recovered_cents"] == 35_000
    assert may["outstanding_cents"] == 65_000
    june = disbursements.disbursements_report(store, as_of="2026-06-30")["totals"]
    assert june["recovered_cents"] == 100_000
    assert june["outstanding_cents"] == 0


def test_money_case8_approved_write_off_and_older_bundle(clinic, tmp_path):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Interpreter fee",
        amount_cents=50_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="interpreter",
        incurred_on="2026-03-02",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-03-03",
    )
    disbursements.write_off_disbursement(
        store,
        ACTOR,
        item["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        reason="Matter settled without the cost",
        on="2026-04-16",
    )
    march = _march_totals(store)
    assert march["approved_unpaid_cents"] == 50_000
    assert march["written_off_cents"] == 0
    assert march["paid_cents"] == 0
    april = disbursements.disbursements_report(store, as_of="2026-04-30")["totals"]
    assert april["approved_unpaid_cents"] == 0
    assert april["written_off_cents"] == 50_000
    assert april["paid_cents"] == 0

    # A bundle from before movements existed has no movement
    # table; it still imports, with stored totals as they were.
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 46
    del bundle["tables"]["disbursement_movements"]
    restored = Store(tmp_path / "older.db")
    try:
        transfer.import_bundle(restored, ACTOR, bundle)
        totals = disbursements.disbursements_report(restored, as_of="2026-04-30")["totals"]
        assert totals["written_off_cents"] == 50_000
    finally:
        restored.close()
