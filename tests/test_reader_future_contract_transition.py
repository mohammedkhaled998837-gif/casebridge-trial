"""Future-dated supplier-contract movements must not move today.

Hand calculation: one contract worth 12,000.00 a year (1,200,000
cents), 2026-01-01 to 2027-12-31, notice 90 days, so the notice
deadline is 2027-10-02. Activating, giving notice, or ending it on
a day that has not happened yet must be refused by name and leave
the contract (and its 1,200,000 annual value in the report)
untouched; the contract period itself is a plan and may extend
into the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import procurement
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_contract_transition_refused_by_name(clinic):
    store = clinic["store"]
    supplier = procurement.add_supplier(store, ACTOR, name="City Interpreters Ltd")
    contract = procurement.add_contract(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Interpreting framework",
        starts_on="2026-01-01",
        ends_on="2027-12-31",
        notice_days=90,
        annual_value_cents=1_200_000,
        auto_renew=True,
    )
    assert contract["notice_deadline_on"] == "2027-10-02"

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement.transition_contract(store, ACTOR, contract["id"], to_status="active", on=FUTURE)
    assert procurement.list_contracts(store)[0]["status"] == "draft"

    procurement.transition_contract(
        store, ACTOR, contract["id"], to_status="active", on="2026-01-01"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement.transition_contract(
            store, ACTOR, contract["id"], to_status="notice_given", on=FUTURE
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement.transition_contract(
            store,
            ACTOR,
            contract["id"],
            to_status="ended",
            on=FUTURE,
            note="Supplier agreed early ending",
        )
    current = procurement.list_contracts(store)[0]
    assert current["status"] == "active"
    assert current["notice_given_on"] is None
    assert current["ended_on"] is None
    rows = procurement.contracts_report_rows(store, date.today())
    assert rows["annual_value_cents"] == 1_200_000

    noticed = procurement.transition_contract(
        store, ACTOR, contract["id"], to_status="notice_given", on=date.today().isoformat()
    )
    assert noticed["status"] == "notice_given"
    assert noticed["notice_given_on"] == date.today().isoformat()
