"""Reader: one bank reference cannot record the same donation twice.

Hand calculation: one received donation of 75.00 (7500 cents) with
reference BANK-75 leaves 7500 cents received. The same reference copied
with full-width letters is the same bank payment, so recording it again
must be refused and the received total must stay 7500, not become 15000.
"""

import pytest

from casebridge import donations
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def test_full_width_copy_of_donation_reference_is_refused(clinic):
    store = clinic["store"]
    donations.record_donation(
        store, ACTOR, amount_cents=7500, received_on="2026-12-20", reference="BANK-75"
    )

    with pytest.raises(RuleError, match="already exists"):
        donations.record_donation(
            store, ACTOR, amount_cents=7500, received_on="2026-12-20", reference="ＢＡＮＫ-75"
        )

    listed = donations.list_donations(store)
    assert [row["amount_cents"] for row in listed] == [7500]
    assert sum(row["amount_cents"] for row in listed) == 7500
