"""Confidential waste: fill, scheduling, witnessed collection."""

import pytest

from casebridge import confidential_waste
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _bin(store, **kw):
    defaults = dict(code="CW-1", location_detail="SECRET-CUPBOARD", capacity_litres=120)
    defaults.update(kw)
    return confidential_waste.add_bin(store, ACTOR, **defaults)


def test_full_bin_needs_collection_until_scheduled(clinic):
    store = clinic["store"]
    waste_bin = _bin(store)
    filled = confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=95)
    assert filled["full"] is None  # no clinic percent stated, not assessed
    listed = confidential_waste.list_bins(store, full_percent=90)
    assert listed[0]["full"] is True
    assert listed[0]["needs_collection"] is True
    collection = confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-08"
    )
    detail = confidential_waste.bin_detail(store.conn, waste_bin["id"])
    assert detail["needs_collection"] is False
    assert detail["scheduled_collection"]["collection_id"] == collection["id"]
    with pytest.raises(RuleError, match="already has a scheduled"):
        confidential_waste.schedule_collection(
            store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-09"
        )


def test_collection_requires_witness_and_certificate(clinic):
    store = clinic["store"]
    waste_bin = _bin(store)
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=90)
    collection = confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-08"
    )
    with pytest.raises(ValidationError, match="witness"):
        confidential_waste.record_collection(
            store, ACTOR, collection["id"], outcome="collected", certificate_ref="CERT-1"
        )
    with pytest.raises(ValidationError, match="certificate"):
        confidential_waste.record_collection(
            store,
            ACTOR,
            collection["id"],
            outcome="collected",
            witnessed_by_staff_id=clinic["attorney"]["id"],
        )
    done = confidential_waste.record_collection(
        store,
        ACTOR,
        collection["id"],
        outcome="collected",
        witnessed_by_staff_id=clinic["attorney"]["id"],
        certificate_ref="SECRET-CERT",
        weight_grams=18_500,
        on="2026-12-08",
    )
    assert done["status"] == "collected"
    detail = confidential_waste.bin_detail(store.conn, waste_bin["id"])
    assert detail["fill_percent"] == 0
    assert detail["last_emptied_on"] == "2026-12-08"
    report = confidential_waste.waste_report(store, as_of="2026-12-09", full_percent=90)
    assert "SECRET-CUPBOARD" not in str(report)
    assert "SECRET-CERT" not in str(report)
    assert report["totals"]["total_weight_grams"] == 18_500


def test_missed_collection_and_retire_guards(clinic):
    store = clinic["store"]
    waste_bin = _bin(store)
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=50)
    with pytest.raises(RuleError, match="empty it"):
        confidential_waste.retire_bin(store, ACTOR, waste_bin["id"])
    collection = confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-08"
    )
    report = confidential_waste.waste_report(store, as_of="2026-12-10", full_percent=90)
    assert report["totals"]["overdue_collections"] == 1
    missed = confidential_waste.record_collection(
        store,
        ACTOR,
        collection["id"],
        outcome="missed",
        on="2026-12-10",
        note="contractor did not attend",
    )
    assert missed["status"] == "missed"
    with pytest.raises(StateError):
        confidential_waste.record_collection(
            store, ACTOR, collection["id"], outcome="missed", note="again"
        )
    # Rebook, collect, then retire the empty bin.
    second = confidential_waste.schedule_collection(
        store, ACTOR, bin_id=waste_bin["id"], scheduled_on="2026-12-12"
    )
    confidential_waste.record_collection(
        store,
        ACTOR,
        second["id"],
        outcome="collected",
        witnessed_by_staff_id=clinic["supervisor"]["id"],
        certificate_ref="CERT-2",
        on="2026-12-12",
    )
    retired = confidential_waste.retire_bin(store, ACTOR, waste_bin["id"])
    assert retired["status"] == "retired"
    assert retired["missed_collections"] == 1


def test_full_percent_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    waste_bin = _bin(store)
    confidential_waste.record_fill(store, ACTOR, waste_bin["id"], fill_percent=85)
    # Hand totals: one active bin at 85%, no collection scheduled.
    listed = confidential_waste.list_bins(store, full_percent=80)
    assert listed[0]["full"] is True
    assert listed[0]["needs_collection"] is True
    listed = confidential_waste.list_bins(store, full_percent=85)
    assert listed[0]["full"] is True  # boundary is inclusive
    listed = confidential_waste.list_bins(store, full_percent=90)
    assert listed[0]["full"] is False
    assert listed[0]["needs_collection"] is False
    listed = confidential_waste.list_bins(store)
    assert listed[0]["full"] is None  # not assessed, never invented 90
    assert listed[0]["needs_collection"] is None
    report = confidential_waste.waste_report(store, as_of="2026-12-09", full_percent=80)
    assert report["full_percent"] == 80
    assert report["totals"]["full_bins"] == 1
    assert report["totals"]["bins_needing_collection"] == 1
    report = confidential_waste.waste_report(store, as_of="2026-12-09", full_percent=None)
    assert report["full_percent"] is None
    assert report["totals"]["full_bins"] is None
    assert report["totals"]["bins_needing_collection"] is None
    assert report["full_bins"] == []
    with pytest.raises(ValidationError, match="full_percent"):
        confidential_waste.waste_report(store, full_percent=0)
    with pytest.raises(ValidationError, match="full_percent"):
        confidential_waste.list_bins(store, full_percent=True)
