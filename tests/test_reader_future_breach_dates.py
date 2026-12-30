"""Reader: a breach cannot be discovered, contained or closed tomorrow.

Hand check: discovered 2026-12-20, the regulator deadline is three
days later, 2026-12-23. A discovered/occurred date, a containment
transition, or a breach action completed after today is refused by
field name and records nothing; the same steps dated in the past pass.
"""

from datetime import date, timedelta

import pytest

from casebridge import data_protection as data_breaches
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def _add(clinic, **kw):
    kw.setdefault("summary", "Case summary emailed to wrong recipient")
    kw.setdefault("discovered_on", "2026-12-20")
    kw.setdefault("severity", "high")
    return data_breaches.add_breach(clinic["store"], ACTOR, **kw)


def test_future_breach_dates_refused_by_name(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="discovered_on cannot be in the future"):
        _add(clinic, discovered_on=FUTURE)
    with pytest.raises(ValidationError, match="occurred_on cannot be in the future"):
        _add(clinic, occurred_on=FUTURE)
    assert data_breaches.list_breaches(store) == []

    breach = _add(clinic)
    assert breach["regulator_due_on"] == "2026-12-23"

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        data_breaches.transition_breach(
            store,
            ACTOR,
            breach["id"],
            to_status="contained",
            on=FUTURE,
            note="Recipient deleted the email",
        )
    with_action = data_breaches.add_breach_action(
        store, ACTOR, breach_id=breach["id"], title="Retrain sender", due_on="2027-01-15"
    )
    action_id = with_action["actions"][0]["id"]
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        data_breaches.resolve_breach_action(
            store, ACTOR, action_id, status="done", evidence="Training done", on=FUTURE
        )

    # The refused steps recorded nothing; past-dated steps still pass.
    detail = data_breaches.list_breaches(store)[0]
    assert detail["status"] == "reported"
    assert detail["contained_on"] is None
    assert detail["actions"][0]["status"] == "open"
    contained = data_breaches.transition_breach(
        store,
        ACTOR,
        breach["id"],
        to_status="contained",
        on="2026-12-21",
        note="Recipient deleted the email",
    )
    assert contained["contained_on"] == "2026-12-21"
    resolved = data_breaches.resolve_breach_action(
        store, ACTOR, action_id, status="done", evidence="Training done", on="2026-12-22"
    )
    assert resolved["actions"][0]["completed_on"] == "2026-12-22"
