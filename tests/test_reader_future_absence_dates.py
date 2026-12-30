"""Reader: absence steps that already happened cannot be future-dated.

Hand check: an absence 2026-12-20..2026-12-27 spans 8 days. A
decision, cancellation, completion or handover resolution dated
17 days after today must be refused by field name and record
nothing; the same steps dated in the past go through. Requesting
a future absence stays legal: that is a plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import absence
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_absence_steps_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    entry = absence.request_absence(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        starts_on="2026-12-20",
        ends_on="2026-12-27",
    )
    assert entry["days"] == 8 and entry["status"] == "requested"
    item = absence.add_handover_item(
        store, ACTOR, absence_id=entry["id"], title="Cover the intake rota"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        absence.decide_absence(
            store,
            ACTOR,
            entry["id"],
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
            cover_required_days=30,
            on=future,
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        absence.transition_absence(store, ACTOR, entry["id"], to_status="cancelled", on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        absence.resolve_handover_item(
            store, ACTOR, item["id"], to_status="done", evidence="Handed over", on=future
        )
    detail = absence.list_absences(store, staff_id=clinic["attorney"]["id"])[0]
    assert detail["status"] == "requested" and detail["handover_open"] == 1

    approved = absence.decide_absence(
        store,
        ACTOR,
        entry["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        cover_required_days=30,
        on="2026-12-19",
    )
    assert approved["status"] == "approved"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        absence.transition_absence(store, ACTOR, entry["id"], to_status="completed", on=future)
    absence.resolve_handover_item(
        store, ACTOR, item["id"], to_status="done", evidence="Handed over", on="2026-12-28"
    )
    done = absence.transition_absence(
        store, ACTOR, entry["id"], to_status="completed", on="2026-12-28"
    )
    assert done["status"] == "completed"
