"""Client transport vouchers: batches, issue guards, resolution, report."""

import pytest

from casebridge import client_transport
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter, make_person


def _batch(store, **kw):
    defaults = dict(
        code="BUS-2026",
        mode="bus",
        face_value_cents=250,
        quantity=3,
        purchased_on="2026-12-01",
        expires_on="2027-03-31",
    )
    defaults.update(kw)
    return client_transport.add_batch(store, ACTOR, **defaults)


def test_issue_redeem_and_derived_stock(clinic):
    store = clinic["store"]
    batch = _batch(store)
    person = make_person(store)
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
        reason="court attendance",
    )
    assert voucher["status"] == "issued"
    assert voucher["expires_on"] == "2027-03-31"  # inherits batch expiry
    detail = client_transport.batch_detail(store.conn, batch["id"])
    assert detail["remaining"] == 2
    assert detail["outstanding_value_cents"] == 250
    resolved = client_transport.resolve_voucher(
        store, ACTOR, voucher["id"], outcome="redeemed", on="2026-12-03"
    )
    assert resolved["status"] == "redeemed"
    with pytest.raises(StateError):
        client_transport.resolve_voucher(store, ACTOR, voucher["id"], outcome="redeemed")


def test_over_issue_and_duplicate_guard(clinic):
    store = clinic["store"]
    batch = _batch(store, quantity=1)
    person = make_person(store)
    other = make_person(store, name="Jo Kim")
    client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
    )
    with pytest.raises(RuleError, match="no vouchers remaining"):
        client_transport.issue_voucher(
            store,
            ACTOR,
            batch_id=batch["id"],
            person_id=other["id"],
            issued_by_staff_id=clinic["attorney"]["id"],
            issued_on="2026-12-02",
        )
    batch2 = _batch(store, code="BUS-2027")
    with pytest.raises(RuleError, match="already holds"):
        client_transport.issue_voucher(
            store,
            ACTOR,
            batch_id=batch2["id"],
            person_id=person["id"],
            issued_by_staff_id=clinic["attorney"]["id"],
            issued_on="2026-12-02",
        )


def test_matter_must_belong_to_person(clinic):
    store = clinic["store"]
    batch = _batch(store)
    person, _intake, matter = make_matter(clinic)
    other = make_person(store, name="Jo Kim")
    with pytest.raises(RuleError, match="does not belong"):
        client_transport.issue_voucher(
            store,
            ACTOR,
            batch_id=batch["id"],
            person_id=other["id"],
            matter_id=matter["id"],
            issued_by_staff_id=clinic["attorney"]["id"],
            issued_on="2026-12-02",
        )
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        matter_id=matter["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
    )
    assert voucher["matter_id"] == matter["id"]


def test_expiry_sweep_and_redeem_after_expiry_refused(clinic):
    store = clinic["store"]
    batch = _batch(store, expires_on="2026-12-10")
    person = make_person(store)
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
    )
    with pytest.raises(RuleError, match="expired voucher cannot be redeemed"):
        client_transport.resolve_voucher(
            store, ACTOR, voucher["id"], outcome="redeemed", on="2026-12-11"
        )
    report = client_transport.transport_report(store, as_of="2026-12-11")
    assert report["totals"]["past_expiry"] == 1
    assert report["totals"]["low_stock_batches"] == 0  # expired batch is not low stock
    swept = client_transport.expire_vouchers(store, ACTOR, as_of="2026-12-11")
    assert swept["expired"] == 1
    assert client_transport.expire_vouchers(store, ACTOR, as_of="2026-12-11")["expired"] == 0


def test_close_gated_on_outstanding_and_validation(clinic):
    store = clinic["store"]
    batch = _batch(store)
    person = make_person(store)
    voucher = client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
    )
    with pytest.raises(RuleError, match="outstanding"):
        client_transport.close_batch(store, ACTOR, batch["id"])
    with pytest.raises(ValidationError, match="requires a note"):
        client_transport.resolve_voucher(store, ACTOR, voucher["id"], outcome="lost")
    client_transport.resolve_voucher(
        store, ACTOR, voucher["id"], outcome="lost", on="2026-12-03", note="reported lost"
    )
    closed = client_transport.close_batch(store, ACTOR, batch["id"], on="2026-12-04")
    assert closed["status"] == "closed"
    with pytest.raises(ValidationError):
        _batch(store, code="X", face_value_cents=0)
    with pytest.raises(RuleError, match="already exists"):
        _batch(store)


def test_report_omits_reasons(clinic):
    store = clinic["store"]
    batch = _batch(store)
    person = make_person(store)
    client_transport.issue_voucher(
        store,
        ACTOR,
        batch_id=batch["id"],
        person_id=person["id"],
        issued_by_staff_id=clinic["attorney"]["id"],
        issued_on="2026-12-02",
        reason="SECRET-REASON",
    )
    report = client_transport.transport_report(store, as_of="2026-12-03")
    assert "SECRET-REASON" not in str(report)
    assert report["by_mode"]["bus"]["outstanding_value_cents"] == 250
    assert report["totals"]["outstanding"] == 1
