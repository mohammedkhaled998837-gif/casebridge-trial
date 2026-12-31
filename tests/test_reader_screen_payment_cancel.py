"""Reader proof: cancelling a payment on the screen returns the balance.

Hand calculation: a case payment of 48 (= 48.00 = 4800 cents) and a
client cost claim of 12.50 (= 1250 cents) are approved, so approved
unpaid is 4800 + 1250 and paid is 0. Paying both on the screen moves
paid to 4800 and 1250 and approved unpaid to 0. Undoing both payments
on the screen must return every total to the approved-unpaid figures
exactly; undoing again is refused, and paying again works once only.
"""

import pytest

from casebridge import expense_claims
from casebridge.errors import CasebridgeError
from casebridge.screen import Screen

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"


def _totals(screen):
    return expense_claims.disbursements_report(screen.store)["totals"]


def test_screen_payment_cancel_returns_balance_exactly(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "s.db"), str(choices))
    t = {"token": screen.token}
    h = lambda p, **f: screen.handle(p, {**t, **f})  # noqa: E731
    h("/staff", name="Ana", role="attorney", languages="en")
    h("/staff", name="Boss", role="supervisor", languages="en")
    h("/import-preview", text=HEADER + "Sam Lee,en,3,2100,sam@example.org\n")
    h("/import-apply")
    h("/intake", person_id="1", issue_area="housing", summary="x", received_on="2026-01-05")
    h("/screen", intake_id="1", screener_id="1")
    h("/accept", intake_id="1", title="Sam", opened_on="2026-01-06", lead_staff_id="1")
    h(
        "/disbursement",
        matter_id="1",
        description="fee",
        amount_cents="48",
        requested_by_staff_id="1",
        incurred_on="2026-01-10",
    )
    h(
        "/disbursement-decide",
        disbursement_id="1",
        decision="approved",
        decided_by_staff_id="2",
        on="2026-01-11",
        note="",
    )
    h(
        "/expense",
        person_id="1",
        description="bus",
        amount_cents="12.50",
        expense_on="2026-01-10",
        receipt_ref="r1",
    )
    h(
        "/expense-decide",
        claim_id="1",
        decision="approved",
        decided_by_staff_id="2",
        on="2026-01-11",
        note="",
    )
    before = _totals(screen)
    assert before["approved_unpaid_cents"] == 4800
    assert before["expense_approved_unpaid_cents"] == 1250
    assert before["paid_cents"] == 0
    assert before["expense_paid_cents"] == 0
    assert before["outstanding_cents"] == 0

    h("/pay", disbursement_id="1", on="2026-01-12")
    h("/expense-pay", claim_id="1", on="2026-01-12")
    paid = _totals(screen)
    assert paid["paid_cents"] == 4800
    assert paid["expense_paid_cents"] == 1250
    assert paid["approved_unpaid_cents"] == 0
    assert paid["expense_approved_unpaid_cents"] == 0
    assert paid["outstanding_cents"] == 4800

    h("/reverse-disbursement-payment", disbursement_id="1", reason="wrong amount", on="2026-01-12")
    h("/reverse-expense-payment", claim_id="1", reason="paid twice in bank", on="2026-01-12")
    after = _totals(screen)
    for key in (
        "approved_unpaid_cents",
        "expense_approved_unpaid_cents",
        "paid_cents",
        "expense_paid_cents",
        "outstanding_cents",
        "committed_cents",
    ):
        assert after[key] == before[key], key

    # A second undo of the same payment is refused, totals unchanged.
    with pytest.raises(CasebridgeError, match="not paid"):
        h("/reverse-disbursement-payment", disbursement_id="1", reason="again", on="2026-01-12")
    with pytest.raises(CasebridgeError, match="not paid"):
        h("/reverse-expense-payment", claim_id="1", reason="again", on="2026-01-12")
    assert _totals(screen)["paid_cents"] == 0

    # Paying again after the undo works once, never twice.
    h("/pay", disbursement_id="1", on="2026-01-13")
    with pytest.raises(CasebridgeError, match="Already paid"):
        h("/pay", disbursement_id="1", on="2026-01-13")
    assert _totals(screen)["paid_cents"] == 4800
    screen.store.close()
