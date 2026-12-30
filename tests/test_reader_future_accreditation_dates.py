"""Future-dated accreditation steps are refused by field name.

Hand calculation: the seeded standard has 8 criteria. Assessing one
criterion, verifying it, moving the cycle on, or completing a
corrective action with a date after today must record nothing: the
assessment stays pending with no assessed/verified date, the cycle
stays in ``preparing``, and the action stays ``open`` with no
completion date. The same steps dated in the past go through, and a
future target date for the cycle stays a plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import accreditation
from casebridge.errors import ValidationError
from tests.conftest import ACTOR
from tests.test_accreditation import make_cycle


def test_future_accreditation_steps_refused(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    future = (date.today() + timedelta(days=17)).isoformat()
    readiness = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    assert readiness["criteria_total"] == 8
    assessment = readiness["assessments"][0]

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        accreditation.assess_criterion(
            store,
            ACTOR,
            assessment["id"],
            result="met",
            evidence_ref="evidence/gov-1.pdf",
            assessed_by_staff_id=clinic["attorney"]["id"],
            on=future,
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        accreditation.transition_cycle(
            store, ACTOR, cycle["id"], to_status="self_assessment", on=future
        )
    action = accreditation.create_action(
        store, ACTOR, cycle_id=cycle["id"], title="Fix file review", due_on=future
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        accreditation.transition_action(
            store, ACTOR, action["id"], to_status="done", evidence="done.pdf", on=future
        )

    readiness = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    row = readiness["assessments"][0]
    assert row["result"] == "pending"
    assert row["assessed_on"] is None
    assert readiness["criteria_pending"] == 8
    cycles = accreditation.list_cycles(store)
    assert cycles[0]["status"] == "preparing"
    actions = accreditation.list_actions(store)
    assert actions[0]["status"] == "open"
    assert actions[0]["completed_on"] is None

    past = (date.today() - timedelta(days=9)).isoformat()
    assessed = accreditation.assess_criterion(
        store,
        ACTOR,
        assessment["id"],
        result="met",
        evidence_ref="evidence/gov-1.pdf",
        assessed_by_staff_id=clinic["attorney"]["id"],
        on=past,
    )
    assert assessed["result"] == "met"
    assert assessed["assessed_on"] == past
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        accreditation.verify_assessment(
            store,
            ACTOR,
            assessment["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on=future,
        )
    verified = accreditation.verify_assessment(
        store, ACTOR, assessment["id"], verified_by_staff_id=clinic["supervisor"]["id"], on=past
    )
    assert verified["verified_on"] == past
    moved = accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="self_assessment", on=past
    )
    assert moved["status"] == "self_assessment"
    done = accreditation.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="done.pdf", on=past
    )
    assert done["status"] == "done"
    assert done["completed_on"] == past
