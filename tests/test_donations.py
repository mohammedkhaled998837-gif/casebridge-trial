"""Donations: appeals, donor privacy guards, pledges, thanking, report."""

import pytest

from casebridge import donations
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _appeal(clinic, **kw):
    kw.setdefault("code", "WINTER26")
    kw.setdefault("title", "Winter appeal")
    kw.setdefault("starts_on", "2026-01-01")
    kw.setdefault("ends_on", "2026-03-31")
    kw.setdefault("target_cents", 100_000)
    return donations.add_appeal(clinic["store"], ACTOR, **kw)


def _active_appeal(clinic, **kw):
    appeal = _appeal(clinic, **kw)
    return donations.transition_appeal(
        clinic["store"], ACTOR, appeal["id"], to_status="active", on="2026-01-01"
    )


def _donor(clinic, **kw):
    kw.setdefault("name", "Pat Donor")
    return donations.add_donor(clinic["store"], ACTOR, **kw)


def test_appeal_lifecycle_and_target(clinic):
    store = clinic["store"]
    appeal = _appeal(clinic)
    with pytest.raises(RuleError):
        _appeal(clinic)  # duplicate code
    with pytest.raises(ValidationError):
        _appeal(clinic, code="X", ends_on="2026-01-01")
    with pytest.raises(StateError):
        donations.record_donation(store, ACTOR, amount_cents=500, appeal_id=appeal["id"])
    donations.transition_appeal(store, ACTOR, appeal["id"], to_status="active", on="2026-01-01")
    donor = _donor(clinic)
    gift = donations.record_donation(
        store,
        ACTOR,
        amount_cents=60_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        appeal_id=appeal["id"],
        reference="DON-1",
    )
    assert gift["restriction"] == "unrestricted"
    with pytest.raises(RuleError):
        donations.record_donation(
            store, ACTOR, amount_cents=100, received_on="2026-01-11", reference="don-1"
        )
    pending = donations.record_donation(
        store,
        ACTOR,
        amount_cents=40_000,
        received_on="2026-01-12",
        appeal_id=appeal["id"],
        status="pending",
    )
    with pytest.raises(RuleError):
        donations.transition_appeal(store, ACTOR, appeal["id"], to_status="closed")
    donations.transition_donation(
        store, ACTOR, pending["id"], to_status="received", on="2026-01-13"
    )
    listed = donations.list_appeals(store, status="active", as_of="2026-02-01")
    assert listed[0]["received_cents"] == 100_000
    assert listed[0]["pct_of_target"] == 100.0 and listed[0]["target_met"]
    closed = donations.transition_appeal(
        store, ACTOR, appeal["id"], to_status="closed", on="2026-04-01"
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        donations.transition_appeal(store, ACTOR, appeal["id"], to_status="active")


def test_restricted_appeal_forces_restriction(clinic):
    store = clinic["store"]
    appeal = _active_appeal(clinic, code="HOUSING", restricted=True)
    gift = donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-01-10", appeal_id=appeal["id"]
    )
    assert gift["restriction"] == "restricted"
    with pytest.raises(RuleError):
        donations.record_donation(
            store,
            ACTOR,
            amount_cents=1_000,
            received_on="2026-01-10",
            appeal_id=appeal["id"],
            restriction="unrestricted",
        )


def test_donor_guards_and_do_not_contact(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        _donor(clinic, consent_to_contact=True)  # no contact
    with pytest.raises(ValidationError):
        _donor(clinic, name="Anon", anonymous=True, consent_to_contact=True, contact="a@b.c")
    donor = _donor(clinic, contact="pat@example.org", consent_to_contact=True)
    with pytest.raises(RuleError):
        _donor(clinic, name="pat  donor")  # normalised duplicate
    updated = donations.transition_donor(store, ACTOR, donor["id"], to_status="do_not_contact")
    assert updated["contact"] == "" and updated["consent_to_contact"] == 0
    with pytest.raises(StateError):
        donations.transition_donor(store, ACTOR, donor["id"], to_status="do_not_contact")
    assert donations.list_donors(store, status="do_not_contact")[0]["id"] == donor["id"]


def test_gift_aid_and_thanking_rules(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        donations.record_donation(store, ACTOR, amount_cents=100, gift_aid_declared=True)
    anon = _donor(clinic, name="Anonymous Friend", anonymous=True)
    with pytest.raises(RuleError):
        donations.record_donation(
            store, ACTOR, amount_cents=100, donor_id=anon["id"], gift_aid_declared=True
        )
    donor = _donor(clinic)
    gift = donations.record_donation(
        store,
        ACTOR,
        amount_cents=2_500,
        received_on="2026-01-05",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    assert donations.list_donations(store, as_of="2026-01-20", thank_target_days=7)[0][
        "thank_overdue"
    ]
    thanked = donations.thank_donation(store, ACTOR, gift["id"], on="2026-01-21")
    assert thanked["thanked_on"] == "2026-01-21" and not thanked["thank_overdue"]
    with pytest.raises(StateError):
        donations.thank_donation(store, ACTOR, gift["id"], on="2026-01-22")
    cash = donations.record_donation(store, ACTOR, amount_cents=500, received_on="2026-01-06")
    with pytest.raises(RuleError):
        donations.thank_donation(store, ACTOR, cash["id"], on="2026-01-07")


def test_refund_and_failure_need_reasons(clinic):
    store = clinic["store"]
    gift = donations.record_donation(store, ACTOR, amount_cents=900, received_on="2026-01-05")
    with pytest.raises(ValidationError):
        donations.transition_donation(store, ACTOR, gift["id"], to_status="refunded")
    refunded = donations.transition_donation(
        store, ACTOR, gift["id"], to_status="refunded", on="2026-01-09", reason="Given in error"
    )
    assert refunded["status"] == "refunded"
    with pytest.raises(StateError):
        donations.transition_donation(
            store, ACTOR, gift["id"], to_status="received", on="2026-01-10"
        )
    pending = donations.record_donation(
        store, ACTOR, amount_cents=100, received_on="2026-01-05", status="pending"
    )
    failed = donations.transition_donation(
        store, ACTOR, pending["id"], to_status="failed", on="2026-01-06", reason="Card declined"
    )
    assert failed["status"] == "failed"


def test_pledge_instalments_advance_and_complete(clinic):
    store = clinic["store"]
    donor = _donor(clinic)
    pledge = donations.add_pledge(
        store,
        ACTOR,
        donor_id=donor["id"],
        amount_cents=1_000,
        frequency="monthly",
        starts_on="2026-01-15",
        instalments_total=2,
    )
    assert pledge["next_due_on"] == "2026-01-15"
    assert donations.list_pledges(store, as_of="2026-01-20")[0]["overdue"]
    other = _donor(clinic, name="Other Person")
    with pytest.raises(RuleError):
        donations.record_donation(
            store,
            ACTOR,
            amount_cents=1_000,
            received_on="2026-01-15",
            donor_id=other["id"],
            pledge_id=pledge["id"],
        )
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-01-15", pledge_id=pledge["id"]
    )
    after_one = donations.list_pledges(store, as_of="2026-01-16")[0]
    assert after_one["instalments_paid"] == 1 and after_one["next_due_on"] == "2026-02-14"
    assert after_one["paid_cents"] == 1_000 and not after_one["overdue"]
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-02-14", pledge_id=pledge["id"]
    )
    done = donations.list_pledges(store, status="completed")[0]
    assert done["instalments_paid"] == 2
    with pytest.raises(StateError):
        donations.record_donation(
            store, ACTOR, amount_cents=1_000, received_on="2026-03-01", pledge_id=pledge["id"]
        )


def test_pledge_pause_cancel_and_archive_guard(clinic):
    store = clinic["store"]
    donor = _donor(clinic)
    pledge = donations.add_pledge(store, ACTOR, donor_id=donor["id"], amount_cents=500)
    with pytest.raises(RuleError):
        donations.transition_donor(store, ACTOR, donor["id"], to_status="archived")
    paused = donations.transition_pledge(store, ACTOR, pledge["id"], to_status="paused")
    assert paused["status"] == "paused"
    donations.transition_pledge(store, ACTOR, pledge["id"], to_status="active")
    with pytest.raises(ValidationError):
        donations.transition_pledge(store, ACTOR, pledge["id"], to_status="cancelled")
    donations.transition_pledge(
        store, ACTOR, pledge["id"], to_status="cancelled", note="Donor asked to stop"
    )
    archived = donations.transition_donor(store, ACTOR, donor["id"], to_status="archived")
    assert archived["status"] == "archived"
    with pytest.raises(StateError):
        donations.add_pledge(store, ACTOR, donor_id=donor["id"], amount_cents=100)
    with pytest.raises(StateError):
        donations.record_donation(store, ACTOR, amount_cents=100, donor_id=donor["id"])


def test_donations_report_aggregates(clinic):
    store = clinic["store"]
    appeal = _active_appeal(clinic)
    donor = _donor(clinic)
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=3_000,
        received_on="2026-01-05",
        donor_id=donor["id"],
        appeal_id=appeal["id"],
        gift_aid_declared=True,
    )
    donations.record_donation(
        store, ACTOR, amount_cents=700, received_on="2026-01-06", method="cash"
    )
    donations.add_pledge(
        store, ACTOR, donor_id=donor["id"], amount_cents=1_200, starts_on="2026-01-01"
    )
    report = donations.donations_report(store, as_of="2026-02-01", thank_target_days=7)
    totals = report["totals"]
    assert totals["received_cents"] == 3_700
    assert totals["anonymous_cents"] == 700
    assert totals["gift_aid_declared_cents"] == 3_000
    assert totals["thank_overdue"] == 1 and totals["overdue_pledges"] == 1
    assert totals["pledged_monthly_equivalent_cents"] == 1_200
    assert report["by_method_cents"] == {"bank_transfer": 3_000, "cash": 700}
    assert "Pat Donor" not in str(report["totals"])


def test_merge_donors_moves_history_and_keeps_consent_safe(clinic):
    store = clinic["store"]
    target = _donor(clinic, contact="pat@example.org", consent_to_contact=True)
    source = _donor(clinic, name="P. Donor")
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-01-05", donor_id=source["id"]
    )
    donations.add_pledge(store, ACTOR, donor_id=source["id"], amount_cents=500)
    donations.transition_donor(store, ACTOR, source["id"], to_status="do_not_contact")
    with pytest.raises(ValidationError):
        donations.merge_donors(store, ACTOR, source_id=target["id"], target_id=target["id"])
    merged = donations.merge_donors(
        store, ACTOR, source_id=source["id"], target_id=target["id"], note="Same person"
    )
    assert merged["moved_donations"] == 1 and merged["moved_pledges"] == 1
    assert merged["received_cents"] == 1_000 and merged["active_pledges"] == 1
    # Do-not-contact on either record wins; consent is never widened.
    assert merged["status"] == "do_not_contact"
    assert merged["contact"] == "" and merged["consent_to_contact"] == 0
    archived = donations.list_donors(store, status="archived")
    assert [d["id"] for d in archived] == [source["id"]]
    with pytest.raises(StateError):
        donations.merge_donors(store, ACTOR, source_id=source["id"], target_id=target["id"])


def test_thank_target_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    donor = _donor(clinic)
    gift = donations.record_donation(
        store, ACTOR, amount_cents=2_500, received_on="2026-01-05", donor_id=donor["id"]
    )
    # Age on 2026-01-20 is 15 days by hand. No clinic target stated:
    # not assessed (None), never the invented 7.
    listed = donations.list_donations(store, as_of="2026-01-20")
    assert listed[0]["age_days"] == 15
    assert listed[0]["thank_overdue"] is None
    assert (
        donations.list_donations(store, as_of="2026-01-20", thank_target_days=10)[0][
            "thank_overdue"
        ]
        is True
    )
    assert (
        donations.list_donations(store, as_of="2026-01-20", thank_target_days=15)[0][
            "thank_overdue"
        ]
        is False
    )
    assert (
        donations.list_donations(store, as_of="2026-01-20", thank_target_days=20)[0][
            "thank_overdue"
        ]
        is False
    )
    for bad in (-1, True, "7", 3651):
        with pytest.raises(ValidationError, match="thank_target_days"):
            donations.list_donations(store, as_of="2026-01-20", thank_target_days=bad)
    # The report requires the choice explicitly; None = not assessed.
    with pytest.raises(TypeError):
        donations.donations_report(store, as_of="2026-01-20")
    report = donations.donations_report(store, as_of="2026-01-20", thank_target_days=None)
    assert report["thank_target_days"] is None
    assert report["totals"]["thank_overdue"] is None
    assert report["totals"]["unthanked"] == 1
    report = donations.donations_report(store, as_of="2026-01-20", thank_target_days=10)
    assert report["thank_target_days"] == 10
    assert report["totals"]["thank_overdue"] == 1
    assert [d["id"] for d in report["thank_overdue"]] == [gift["id"]]
    # Thanked is never overdue, target or not.
    donations.thank_donation(store, ACTOR, gift["id"], on="2026-01-21")
    thanked = donations.list_donations(store, as_of="2026-02-20")[0]
    assert thanked["thank_overdue"] is False
