"""A declared gift of 100.00 carries 25.00 of reclaim."""

import pytest

from casebridge import attention, donations, gift_aid, observability, transfer
from casebridge.errors import RuleError, ValidationError
from casebridge.store import Store
from tests.conftest import ACTOR, CHOICES

NOV = "2026-11-30"
DEC = "2026-12-11"


def _gift(store):
    donor = donations.add_donor(store, ACTOR, name="Supporter")
    return donations.record_donation(
        store,
        ACTOR,
        donor_id=donor["id"],
        amount_cents=10000,
        received_on="2026-11-12",
        gift_aid_declared=True,
    )


def _claim(store):
    return gift_aid.create_claim(
        store, ACTOR, reference="GA1", period_start="2026-11-01", period_end=NOV
    )["id"]


def _refund(store, gift):
    return donations.transition_donation(
        store, ACTOR, gift["id"], to_status="refunded", reason="return"
    )


def _warnings(store, day):
    report = attention.attention_report(store, as_of=day, choices=CHOICES)
    return [i for i in report["items"] if i["area"] == "gift_aid" and i["severity"] == "high"]


@pytest.mark.parametrize("paid", [False, True])
def test_refund_stays_visible_until_given_back(clinic, desk_on, tmp_path, paid):
    desk_on(NOV)
    store = clinic["store"]
    gift = _gift(store)
    aid_before = gift_aid.gift_aid_report(store, as_of=NOV)
    gifts_before = donations.donations_report(store, as_of=NOV, thank_target_days=14)
    assert aid_before["claims"] == []
    assert aid_before["unclaimed"]["reclaim_available_cents"] == 2500
    assert gifts_before["totals"]["thank_overdue"] == 1
    desk_on(DEC)
    claim = _claim(store)
    gift_aid.submit_claim(store, ACTOR, claim)
    if paid:
        gift_aid.record_payment(store, ACTOR, claim, paid_cents=2500)
    assert not _warnings(store, DEC)
    refund = _refund(store, gift)
    assert refund["gift_aid_reference"] == "GA1"
    assert refund["repayment_due_cents"] == 2500
    assert gift_aid.gift_aid_report(store, as_of=NOV) == aid_before
    assert donations.donations_report(store, as_of=NOV, thank_target_days=14) == gifts_before
    assert (
        donations.donations_report(store, as_of=DEC, thank_target_days=14)["totals"][
            "thank_overdue"
        ]
        == 0
    )
    (warning,) = _warnings(store, DEC)
    assert "GA1" in warning["message"] and "2500" in warning["message"]
    health = observability.health(store)
    assert health["gift_aid_outstanding_cents"] == health["gift_aid_awaiting_payment"] == 0
    with pytest.raises(ValidationError, match="future"):
        gift_aid.record_return(store, ACTOR, claim, amount_cents=2500, on="2026-12-12")
    desk_on("2026-12-12")
    part = gift_aid.record_return(store, ACTOR, claim, amount_cents=1000)
    assert part["repayment_due_cents"] == 1500
    with pytest.raises(RuleError, match="report-gift-aid"):
        gift_aid.record_return(store, ACTOR, claim, amount_cents=1501)
    desk_on("2026-12-13")
    gift_aid.record_return(store, ACTOR, claim, amount_cents=1500)
    assert not _warnings(store, "2026-12-13")
    target = Store(tmp_path / "gifts.db")
    try:
        transfer.import_bundle(target, ACTOR, transfer.export_bundle(store))
        for day, due in ((DEC, 2500), ("2026-12-12", 1500), ("2026-12-13", 0)):
            report = gift_aid.gift_aid_report(target, as_of=day)
            assert report["totals"]["repayment_due_cents"] == due
            assert report["totals"]["reclaim_outstanding_cents"] == 0
            assert bool(_warnings(target, day)) == bool(due)
    finally:
        target.close()


def _claim_of_two(store, desk_on):
    """Gifts of 100.00 and 60.00 claim 40.00. The first is refunded on DEC."""
    desk_on(NOV)
    gift = _gift(store)
    donations.record_donation(
        store, ACTOR, donor_id=gift["donor_id"], amount_cents=6000, gift_aid_declared=True
    )
    desk_on(DEC)
    claim = _claim(store)
    gift_aid.submit_claim(store, ACTOR, claim)
    _refund(store, gift)
    return claim


def _figures(store, day=None):
    row = gift_aid.gift_aid_report(store, as_of=day)["claims"][0]
    return (
        row["status"],
        row["paid_cents"],
        row["returned_cents"],
        row["repayment_due_cents"],
        row["outstanding_cents"],
    )


@pytest.mark.parametrize(
    ("payment", "status", "settled"), [(4000, "paid", "paid"), (1500, "part_paid", "paid")]
)
def test_authority_pays_after_a_refund_in_full_or_reduced(
    clinic, desk_on, payment, status, settled
):
    """40.00 claimed, 25.00 of it refunded: 15.00 stays with the clinic."""
    store = clinic["store"]
    claim = _claim_of_two(store, desk_on)
    assert _figures(store) == ("submitted", 0, 0, 2500, 1500)
    desk_on("2026-12-12")
    gift_aid.record_payment(store, ACTOR, claim, paid_cents=payment)
    assert _figures(store) == (status, payment, 0, 2500, 0)
    desk_on("2026-12-13")
    gift_aid.record_return(store, ACTOR, claim, amount_cents=2500)
    assert _figures(store) == (settled, payment, 2500, 0, 0)
    assert _figures(store, DEC) == ("submitted", 0, 0, 2500, 1500)
    assert _figures(store, "2026-12-12") == (status, payment, 0, 2500, 0)


def test_claim_with_a_refunded_gift_can_be_rejected(clinic, desk_on):
    """The kept gift can be claimed again, and the days before stay as they were."""
    store = clinic["store"]
    claim = _claim_of_two(store, desk_on)
    before = _figures(store, DEC)
    desk_on("2026-12-12")
    gift_aid.reject_claim(store, ACTOR, claim, rejection_detail="late")
    assert _figures(store) == ("rejected", 0, 0, 0, 0)
    assert _figures(store, DEC) == before
    assert gift_aid.gift_aid_report(store)["unclaimed"]["reclaim_available_cents"] == 1500


def test_draft_refund_preserves_prior_membership(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    gift = _gift(store)
    claim = _claim(store)
    before = gift_aid.gift_aid_report(store)
    desk_on(DEC)
    assert _refund(store, gift)["removed_from_draft"]
    assert gift_aid.list_items(store, claim_id=claim) == []
    draft = gift_aid.list_claims(store)[0]
    assert draft["donation_count"] == draft["reclaim_total_cents"] == 0
    with pytest.raises(RuleError, match="gift-aid-claim-cancel"):
        gift_aid.submit_claim(store, ACTOR, claim)
    gift_aid.cancel_claim(store, ACTOR, claim, note="empty")
    assert gift_aid.gift_aid_report(store, as_of=NOV) == before


def test_payment_and_release_history(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    _gift(store)
    claim = _claim(store)
    gift_aid.submit_claim(store, ACTOR, claim)
    before = gift_aid.gift_aid_report(store)
    desk_on(DEC)
    gift_aid.reject_claim(store, ACTOR, claim, rejection_detail="refile")
    assert gift_aid.gift_aid_report(store, as_of=NOV) == before
    assert gift_aid.gift_aid_report(store)["unclaimed"]["donations"] == 1
    second = gift_aid.create_claim(
        store, ACTOR, reference="GA2", period_start="2026-11-01", period_end=NOV
    )["id"]
    gift_aid.submit_claim(store, ACTOR, second)
    gift_aid.record_payment(store, ACTOR, second, paid_cents=500)
    desk_on("2026-12-12")
    gift_aid.record_payment(store, ACTOR, second, paid_cents=2000)
    assert gift_aid.gift_aid_report(store, as_of=DEC)["totals"]["reclaim_paid_cents"] == 500


@pytest.mark.parametrize(
    "days",
    [
        ("2026-11-05", "2026-12-05", "2027-01-05"),
        ("2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31"),
        ("2028-01-31", "2028-02-29", "2028-03-31"),
    ],
)
def test_monthly_pledge_recovers_anchor_after_short_month(store, desk_on, days):
    desk_on(days[0])
    donor = donations.add_donor(store, ACTOR, name="Supporter")
    pledge = donations.add_pledge(
        store,
        ACTOR,
        donor_id=donor["id"],
        amount_cents=2500,
        frequency="monthly",
        starts_on=days[0],
    )
    for index, expected in enumerate(days[1:]):
        desk_on(days[index])
        donations.record_donation(store, ACTOR, pledge_id=pledge["id"], amount_cents=2500)
        assert donations.list_pledges(store)[0]["next_due_on"] == expected
    assert donations.list_pledges(store, as_of=days[0])[0]["next_due_on"] == days[1]


def test_pending_gift_is_not_yet_money_or_reclaim(store, desk_on):
    desk_on(NOV)
    donor = donations.add_donor(store, ACTOR, name="Supporter")
    pledge = donations.add_pledge(
        store, ACTOR, donor_id=donor["id"], amount_cents=10000, frequency="monthly", starts_on=NOV
    )
    gift = donations.record_donation(
        store,
        ACTOR,
        donor_id=donor["id"],
        pledge_id=pledge["id"],
        amount_cents=10000,
        status="pending",
        gift_aid_declared=True,
    )
    before = donations.donations_report(store, as_of=NOV, thank_target_days=14)
    desk_on(DEC)
    donations.transition_donation(store, ACTOR, gift["id"], to_status="received")
    assert donations.list_pledges(store)[0]["next_due_on"] == "2026-12-30"
    assert donations.list_pledges(store, as_of=NOV)[0]["paid_cents"] == 0
    assert gift_aid.gift_aid_report(store, as_of=NOV)["unclaimed"]["donations"] == 0
    assert gift_aid.gift_aid_report(store)["unclaimed"]["reclaim_available_cents"] == 2500
    _refund(store, gift)
    assert donations.donations_report(store, as_of=NOV, thank_target_days=14) == before


@pytest.mark.parametrize("paid", [False, True])
def test_previous_format_draft_and_part_payment(store, tmp_path, desk_on, paid):
    desk_on(NOV)
    gift = _gift(store)
    claim = _claim(store)
    if paid:
        gift_aid.submit_claim(store, ACTOR, claim)
        gift_aid.record_payment(store, ACTOR, claim, paid_cents=500)
    # The previous format had only the cumulative payment. Refunding
    # a gift also left it in a draft, with no separate event recorded.
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 50
    tables = bundle["tables"]
    del tables["gift_aid_movements"], tables["status_changes"]
    desk_on(DEC)
    if not paid:
        donation = tables["donations"][0]
        assert donation["id"] == gift["id"]
        donation.update(status="refunded", refunded_on=DEC)
    target = Store(tmp_path / "previous.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        if paid:
            gift_aid.record_payment(target, ACTOR, claim, paid_cents=2000)
            assert (
                gift_aid.gift_aid_report(target, as_of=NOV)["totals"]["reclaim_paid_cents"] == 500
            )
        else:
            assert (
                gift_aid.gift_aid_report(target, as_of=NOV)["drafts"][0]["reclaim_total_cents"]
                == 2500
            )
            assert gift_aid.gift_aid_report(target)["drafts"][0]["reclaim_total_cents"] == 0
    finally:
        target.close()
