"""Future-dated COSHH movements are refused by name (money-seven case 3).

Hand calculation: a chemical last assessed 120 days ago on a 90-day
interval was due 30 days ago and is overdue. Quarantined 29 days ago
for missing controls, it must stay quarantined with 4 containers when
a satisfactory assessment, a stock delivery and a disposal dated
17 days from now are each refused; a registration whose last
assessment is 17 days from now is refused too and records nothing.
Assessed satisfactory today it returns to use due in exactly
90 days, a delivery of 2 today makes 6 containers, and disposal
today leaves 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import coshh
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_coshh_movements_refused_by_name(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="last_assessed_on cannot be in the future"):
        coshh.add_chemical(
            store,
            ACTOR,
            code="CH-F",
            containers=4,
            assessment_interval_days=90,
            last_assessed_on=future,
        )
    assert coshh.coshh_report(store)["totals"]["chemicals"] == 0

    chemical = coshh.add_chemical(
        store,
        ACTOR,
        code="CH-1",
        containers=4,
        assessment_interval_days=90,
        last_assessed_on=(today - timedelta(days=120)).isoformat(),
    )
    assert chemical["next_assessment_due_on"] == (today - timedelta(days=30)).isoformat()
    assert chemical["assessment_overdue"] is True
    quarantined = coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=False,
        assessed_on=(today - timedelta(days=29)).isoformat(),
        action_detail="Fit locked cabinet",
    )
    assert quarantined["chemical_status"] == "quarantined"

    with pytest.raises(ValidationError, match="assessed_on cannot be in the future"):
        coshh.record_assessment(
            store,
            ACTOR,
            chemical["id"],
            assessed_by_staff_id=attorney,
            controls_in_place=True,
            assessed_on=future,
        )
    with pytest.raises(ValidationError, match="moved_on cannot be in the future"):
        coshh.move_stock(
            store,
            ACTOR,
            chemical["id"],
            moved_by_staff_id=attorney,
            delta_containers=2,
            moved_on=future,
            reason="Delivery",
        )
    with pytest.raises(ValidationError, match="disposed_on cannot be in the future"):
        coshh.dispose_chemical(
            store, ACTOR, chemical["id"], disposal_detail="Contractor", disposed_on=future
        )
    report = coshh.coshh_report(store)
    assert report["totals"]["quarantined"] == 1
    assert report["totals"]["containers"] == 4

    fixed = coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=True,
        assessed_on=today.isoformat(),
    )
    assert fixed["chemical_status"] == "in_use"
    entry = coshh.coshh_report(store)["chemicals"][0]
    assert entry["next_assessment_due_on"] == (today + timedelta(days=90)).isoformat()
    assert entry["assessment_overdue"] is False
    moved = coshh.move_stock(
        store,
        ACTOR,
        chemical["id"],
        moved_by_staff_id=attorney,
        delta_containers=2,
        moved_on=today.isoformat(),
        reason="Delivery",
    )
    assert moved["containers"] == 6
    disposed = coshh.dispose_chemical(
        store, ACTOR, chemical["id"], disposal_detail="Contractor", disposed_on=today.isoformat()
    )
    assert disposed["status"] == "disposed"
    assert disposed["containers"] == 0
