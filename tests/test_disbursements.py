"""Disbursements: segregation, thresholds, recovery, client expenses."""

import pytest

from casebridge import disbursements, intakes
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter, make_person


def _request(clinic, matter, **kw):
    kw.setdefault("matter_id", matter["id"])
    kw.setdefault("description", "Court filing fee")
    kw.setdefault("amount_cents", 12_000)
    kw.setdefault("requested_by_staff_id", clinic["attorney"]["id"])
    kw.setdefault("category", "court_fee")
    kw.setdefault("incurred_on", "2026-01-10")
    return disbursements.request_disbursement(clinic["store"], ACTOR, **kw)


def _paid(clinic, matter, **kw):
    item = _request(clinic, matter, **kw)
    disbursements.decide_disbursement(
        clinic["store"],
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    return disbursements.pay_disbursement(clinic["store"], ACTOR, item["id"], on="2026-01-15")


def test_request_approve_pay_flow(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    item = _request(clinic, matter, recovery_due_on="2026-03-01")
    with pytest.raises(StateError):
        disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-11")
    with pytest.raises(RuleError):
        disbursements.decide_disbursement(
            store,
            ACTOR,
            item["id"],
            decision="approved",
            decided_by_staff_id=clinic["attorney"]["id"],
            choices=CHOICES,
            on="2026-01-12",
        )
    approved = disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    assert approved["status"] == "approved"
    paid = disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-15")
    assert paid["status"] == "paid" and paid["outstanding_cents"] == 12_000
    listed = disbursements.list_disbursements(store, matter_id=matter["id"], as_of="2026-03-05")
    assert listed[0]["recovery_overdue"]


def test_large_amount_needs_supervisor(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paralegal = intakes.add_staff(
        store, ACTOR, name="Jo Fox", role="paralegal", languages="en", capacity=20
    )
    big = _request(clinic, matter, amount_cents=80_000, category="expert_report")
    with pytest.raises(RuleError):
        disbursements.decide_disbursement(
            store,
            ACTOR,
            big["id"],
            decision="approved",
            decided_by_staff_id=paralegal["id"],
            choices=CHOICES,
            on="2026-01-12",
        )
    small = _request(clinic, matter, amount_cents=5_000, description="Bus fare")
    approved = disbursements.decide_disbursement(
        store,
        ACTOR,
        small["id"],
        decision="approved",
        decided_by_staff_id=paralegal["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    assert approved["status"] == "approved"


def test_rejection_and_closed_matter_guard(clinic):
    from casebridge import matters

    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    item = _request(clinic, matter)
    with pytest.raises(ValidationError):
        disbursements.decide_disbursement(
            store,
            ACTOR,
            item["id"],
            decision="rejected",
            decided_by_staff_id=clinic["supervisor"]["id"],
            choices=CHOICES,
            on="2026-01-12",
        )
    rejected = disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="rejected",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
        note="Covered by the grant budget",
    )
    assert rejected["status"] == "rejected"
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="Work finished",
        force_reason="Checklist waived",
    )
    with pytest.raises(RuleError):
        _request(clinic, matter, incurred_on="2026-02-05")
    late = _request(clinic, matter, incurred_on="2026-02-05", note="Invoice arrived after closure")
    assert late["status"] == "requested"


def test_partial_and_full_recovery(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paid = _paid(clinic, matter)
    with pytest.raises(RuleError):
        disbursements.record_recovery(
            store, ACTOR, paid["id"], amount_cents=12_001, on="2026-02-01"
        )
    part = disbursements.record_recovery(
        store, ACTOR, paid["id"], amount_cents=5_000, on="2026-02-01"
    )
    assert part["status"] == "paid" and part["outstanding_cents"] == 7_000
    full = disbursements.record_recovery(
        store, ACTOR, paid["id"], amount_cents=7_000, on="2026-02-10"
    )
    assert full["status"] == "recovered" and full["outstanding_cents"] == 0
    with pytest.raises(StateError):
        disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=1, on="2026-02-11")


def test_write_off_needs_supervisor_and_reason(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paid = _paid(clinic, matter)
    with pytest.raises(RuleError):
        disbursements.write_off_disbursement(
            store,
            ACTOR,
            paid["id"],
            approved_by_staff_id=clinic["attorney"]["id"],
            reason="Unrecoverable",
        )
    written = disbursements.write_off_disbursement(
        store,
        ACTOR,
        paid["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        reason="Other party has no means",
        on="2026-03-01",
    )
    assert written["status"] == "written_off" and written["outstanding_cents"] == 0


def test_client_expense_claim_flow(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    with pytest.raises(ValidationError):
        disbursements.submit_expense_claim(
            store,
            ACTOR,
            person_id=person["id"],
            description="Train fare",
            amount_cents=4_000,
            expense_on="2026-01-20",
            choices=CHOICES,
        )
    other = make_person(store, name="Other Client")
    with pytest.raises(RuleError):
        disbursements.submit_expense_claim(
            store,
            ACTOR,
            person_id=other["id"],
            matter_id=matter["id"],
            description="Bus fare",
            amount_cents=600,
            expense_on="2026-01-20",
            choices=CHOICES,
        )
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Train fare to hearing",
        amount_cents=4_000,
        expense_on="2026-01-20",
        choices=CHOICES,
        receipt_ref="TKT-99",
    )
    assert disbursements.list_expense_claims(store, as_of="2026-02-10")[0]["stale"]
    with pytest.raises(StateError):
        disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-01-21")
    approved = disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-22",
    )
    assert approved["status"] == "approved"
    paid = disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-01-25")
    assert paid["status"] == "paid" and paid["paid_on"] == "2026-01-25"


def test_disbursements_report(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    _paid(clinic, matter, recovery_due_on="2026-02-01")
    _request(clinic, matter, amount_cents=3_000, description="Copies", category="copying")
    disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        description="Bus fare",
        amount_cents=600,
        expense_on="2026-01-05",
        choices=CHOICES,
    )
    report = disbursements.disbursements_report(store, as_of="2026-02-15")
    totals = report["totals"]
    assert totals["awaiting_decision"] == 1
    assert totals["paid_cents"] == 12_000
    assert totals["outstanding_cents"] == 12_000
    assert totals["recovery_overdue"] == 1
    assert totals["expense_stale"] == 1
    assert report["committed_by_category_cents"] == {"court_fee": 12_000}
    assert report["committed_by_matter"] == [{"matter_id": matter["id"], "amount_cents": 12_000}]


def test_matter_cost_summary(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    paid = _paid(clinic, matter)
    disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=2_000, on="2026-02-01")
    _request(clinic, matter, amount_cents=3_000, description="Copies", category="copying")
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Bus fare",
        amount_cents=600,
        expense_on="2026-01-20",
        choices=CHOICES,
    )
    disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-21",
    )
    disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-01-22")
    summary = disbursements.matter_cost_summary(store, matter_id=matter["id"], as_of="2026-02-15")
    totals = summary["totals"]
    assert totals["committed_cents"] == 12_000
    assert totals["recovered_cents"] == 2_000
    assert totals["outstanding_cents"] == 10_000
    assert totals["awaiting_decision_cents"] == 3_000
    assert totals["client_expense_paid_cents"] == 600
    assert summary["committed_by_category_cents"] == {"court_fee": 12_000}


def test_write_off_after_partial_recovery_keeps_paid_and_recovered_totals(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paid = _paid(clinic, matter, amount_cents=10_000)
    disbursements.record_recovery(store, ACTOR, paid["id"], amount_cents=3_000, on="2026-02-01")
    disbursements.write_off_disbursement(
        store,
        ACTOR,
        paid["id"],
        approved_by_staff_id=clinic["supervisor"]["id"],
        reason="Balance unrecoverable",
        on="2026-03-01",
    )
    summary = disbursements.matter_cost_summary(store, matter_id=matter["id"], as_of="2026-03-02")
    report = disbursements.disbursements_report(store, as_of="2026-03-02")
    for totals in (summary["totals"], report["totals"]):
        assert totals["paid_cents"] == 10_000
        assert totals["recovered_cents"] == 3_000
        assert totals["written_off_cents"] == 7_000
        assert totals["outstanding_cents"] == 0
    assert summary["totals"]["committed_cents"] == 10_000
