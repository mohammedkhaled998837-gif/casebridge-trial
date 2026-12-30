"""Future wellbeing movements must not move today's support picture.

Hand calculation: today's check-in has energy 2. A check-in dated
17 days ahead with energy 5 would become the latest row and turn the
trend "improving" before it happened, so it is refused and the trend
still has exactly that one energy-2 row. The attorney has two open
matters and capacity 1 (200% load), so one transfer is proposed; a
decision dated 17 days ahead must leave that action proposed and the
matter with the attorney, while deciding today applies it once.
"""

from datetime import date, timedelta

import pytest

from casebridge import wellbeing
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def test_future_checkin_review_and_transfer_decision_are_refused_by_name(clinic):
    store = clinic["store"]
    attorney_id = clinic["attorney"]["id"]
    supervisor_id = clinic["supervisor"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    wellbeing.record_checkin(
        store,
        ACTOR,
        staff_id=attorney_id,
        energy=2,
        workload=5,
        support=2,
        checked_on=today.isoformat(),
    )
    with pytest.raises(ValidationError, match="checked_on cannot be in the future"):
        wellbeing.record_checkin(
            store, ACTOR, staff_id=attorney_id, energy=5, workload=1, support=5, checked_on=future
        )
    trend = wellbeing.staff_trend(store, attorney_id)
    assert [row["energy"] for row in trend["checkins"]] == [2]
    assert trend["latest"]["checked_on"] == today.isoformat()
    assert trend["energy_direction"] == "insufficient_data"

    with pytest.raises(ValidationError, match="reviewed_on cannot be in the future"):
        wellbeing.start_review(store, ACTOR, reviewer_staff_id=supervisor_id, reviewed_on=future)
    assert store.conn.execute("SELECT COUNT(*) FROM caseload_reviews").fetchone()[0] == 0

    review = wellbeing.start_review(
        store, ACTOR, reviewer_staff_id=supervisor_id, reviewed_on=today.isoformat()
    )
    make_matter(clinic, name="One Person")
    make_matter(clinic, name="Two Person")
    store.conn.execute("UPDATE staff SET capacity = 1 WHERE id = ?", (attorney_id,))
    store.conn.commit()
    proposed = wellbeing.propose_transfers(store, ACTOR, review["id"])
    assert proposed["count"] == 1
    action = proposed["proposed"][0]

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        wellbeing.decide_action(store, ACTOR, action["id"], apply=True, on=future)
    detail = wellbeing.review_detail(store, review["id"])
    assert detail["actions"][0]["status"] == "proposed"
    assert detail["actions"][0]["completed_on"] is None
    lead = store.conn.execute(
        "SELECT lead_staff_id FROM matters WHERE id = ?", (action["matter_id"],)
    ).fetchone()[0]
    assert lead == attorney_id

    applied = wellbeing.decide_action(store, ACTOR, action["id"], apply=True, on=today.isoformat())
    assert applied["status"] == "applied"
    assert applied["completed_on"] == today.isoformat()
    lead = store.conn.execute(
        "SELECT lead_staff_id FROM matters WHERE id = ?", (action["matter_id"],)
    ).fetchone()[0]
    assert lead == supervisor_id
