"""Reader defect (money-seven case 3): site-key movements that
already happened cannot be dated tomorrow.

Hand check: one front-door key. Issuing it 17 days after today must
be refused by field name with the key still available and no issue
row; issuing today with a due-back plan 7 days ahead is legal and
days_held is 0. Returning it 17 days after today must be refused
with the key still issued; returning today makes it available.
Reporting it lost 17 days after today must be refused with the key
still available.
"""

from datetime import date, timedelta

import pytest

from casebridge import site_keys
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def test_future_site_key_movements_refused_by_name(clinic):
    store = clinic["store"]
    key = site_keys.add_key(store, ACTOR, code="K1", label="Front door")
    with pytest.raises(ValidationError, match="issued_on cannot be in the future"):
        site_keys.issue_key(
            store,
            ACTOR,
            key_id=key["id"],
            staff_id=clinic["attorney"]["id"],
            issued_on=FUTURE,
            due_back_on=(TODAY + timedelta(days=24)).isoformat(),
        )
    detail = site_keys.key_detail(store.conn, key["id"])
    assert detail["status"] == "available" and detail["issues"] == []

    issued = site_keys.issue_key(
        store,
        ACTOR,
        key_id=key["id"],
        staff_id=clinic["attorney"]["id"],
        issued_on=TODAY.isoformat(),
        due_back_on=(TODAY + timedelta(days=7)).isoformat(),
    )
    assert issued["status"] == "issued"
    assert issued["current_issue"]["days_held"] == 0

    with pytest.raises(ValidationError, match="returned_on cannot be in the future"):
        site_keys.return_key(store, ACTOR, key_id=key["id"], returned_on=FUTURE)
    assert site_keys.key_detail(store.conn, key["id"])["status"] == "issued"

    returned = site_keys.return_key(store, ACTOR, key_id=key["id"], returned_on=TODAY.isoformat())
    assert returned["status"] == "available"

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        site_keys.report_lost(store, ACTOR, key_id=key["id"], on=FUTURE, note="gone")
    assert site_keys.key_detail(store.conn, key["id"])["status"] == "available"
