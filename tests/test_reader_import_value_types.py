"""Reader bounds: import must refuse wrongly typed money by name.

Hand totals: a 75.00 donation is 7500 cents. A bundle carrying
amount_cents as "75.00" (text), 7500.5 (fractional), true, or -7500
must import nothing at all; the sound 7500 imports as exactly 7500.
"""

import copy

import pytest

from casebridge import donations, transfer
from casebridge.errors import ValidationError
from casebridge.store import Store
from tests.conftest import ACTOR


def _bundle_with(clinic, amount):
    store = clinic["store"]
    donations.record_donation(
        store, ACTOR, amount_cents=7500, received_on="2026-12-01", reference="BND-1"
    )
    bundle = transfer.export_bundle(store)
    bundle = copy.deepcopy(bundle)
    bundle["tables"]["donations"][0]["amount_cents"] = amount
    return bundle


@pytest.mark.parametrize("amount", ["75.00", 7500.5, True, -7500, None])
def test_import_refuses_wrongly_typed_money(clinic, tmp_path, amount):
    bundle = _bundle_with(clinic, amount)
    fresh = Store(tmp_path / "fresh.db")
    try:
        with pytest.raises(ValidationError, match="amount_cents"):
            transfer.import_bundle(fresh, ACTOR, bundle)
        count = fresh.conn.execute("SELECT COUNT(*) FROM donations").fetchone()[0]
        assert count == 0
    finally:
        fresh.close()


def test_import_sound_money_round_trips(clinic, tmp_path):
    bundle = _bundle_with(clinic, 7500)
    fresh = Store(tmp_path / "fresh.db")
    try:
        transfer.import_bundle(fresh, ACTOR, bundle)
        row = fresh.conn.execute(
            "SELECT amount_cents, typeof(amount_cents) FROM donations"
        ).fetchone()
        assert tuple(row) == (7500, "integer")
    finally:
        fresh.close()
