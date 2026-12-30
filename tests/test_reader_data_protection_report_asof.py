"""Past-day data-protection report stands on that day.

Hand calculation: an access request received 2026-03-02 is due
2026-04-01 (30 days), so on 31 March it is open, not overdue and
due within 7 days, with identity still pending. A high-severity
breach discovered 2026-03-02 affecting 25 people has its regulator
deadline on 2026-03-05, so on 31 March it is open, regulator
overdue and unnotified, with one action due 2026-03-20 still open
and overdue. April steps (identity verified 04-05, request
completed 04-10 after 39 days, action done 04-12, breach contained
04-13 and closed 04-15 with regulator notified 04-03, plus a new
request and a critical breach affecting 7 on 04-20) must not move
the March figures; the April report shows 2 requests with 1 open
and 1 completed at a 39-day median, and 2 breaches with 1 open,
regulator overdue and 7 people affected.
"""

from casebridge import data_protection as dp
from tests.conftest import ACTOR


def test_past_day_report_keeps_that_day(clinic):
    store = clinic["store"]
    request = dp.add_request(
        store, ACTOR, kind="access", requester_name="Sam Lee", received_on="2026-03-02"
    )
    breach = dp.add_breach(
        store,
        ACTOR,
        summary="Case summary emailed to wrong recipient",
        discovered_on="2026-03-02",
        category="misdirected_disclosure",
        severity="high",
        affected_count=25,
    )
    with_action = dp.add_breach_action(
        store, ACTOR, breach_id=breach["id"], title="Retrain intake team", due_on="2026-03-20"
    )
    action_id = with_action["actions"][0]["id"]

    march = dp.data_protection_report(store, as_of="2026-03-31")["totals"]
    assert march["requests"] == 1 and march["open_requests"] == 1
    assert march["overdue_requests"] == 0 and march["requests_due_7d"] == 1
    assert march["identity_pending"] == 1 and march["completed_requests"] == 0
    assert march["median_completion_days"] is None
    assert march["breaches"] == 1 and march["open_breaches"] == 1
    assert march["regulator_overdue"] == 1 and march["unnotified_high_severity"] == 1
    assert march["open_breach_actions"] == 1 and march["overdue_breach_actions"] == 1
    assert march["people_affected_open"] == 25

    dp.verify_identity(store, ACTOR, request["id"], method="Passport seen", on="2026-04-05")
    dp.transition_request(
        store,
        ACTOR,
        request["id"],
        to_status="completed",
        on="2026-04-10",
        outcome_note="Records sent",
    )
    dp.resolve_breach_action(
        store, ACTOR, action_id, status="done", evidence="Training delivered", on="2026-04-12"
    )
    dp.transition_breach(
        store,
        ACTOR,
        breach["id"],
        to_status="contained",
        on="2026-04-13",
        note="Recipient confirmed deletion",
    )
    dp.transition_breach(
        store,
        ACTOR,
        breach["id"],
        to_status="closed",
        on="2026-04-15",
        root_cause="Autocomplete picked wrong address",
        regulator_notified_on="2026-04-03",
        subjects_notified_on="2026-04-04",
    )
    dp.add_request(store, ACTOR, kind="erasure", requester_name="Jo Kim", received_on="2026-04-20")
    dp.add_breach(
        store,
        ACTOR,
        summary="Laptop lost",
        discovered_on="2026-04-20",
        category="loss_or_theft",
        severity="critical",
        affected_count=7,
    )

    assert dp.data_protection_report(store, as_of="2026-03-31")["totals"] == march
    listed_requests = dp.list_requests(store, as_of="2026-03-31")
    assert [r["status"] for r in listed_requests] == ["received"]
    assert listed_requests[0]["identity_verified_on"] is None
    assert dp.list_requests(store, status="completed", as_of="2026-03-31") == []
    listed_breaches = dp.list_breaches(store, as_of="2026-03-31")
    assert [b["status"] for b in listed_breaches] == ["reported"]
    assert listed_breaches[0]["regulator_notified_on"] is None
    assert listed_breaches[0]["actions"][0]["status"] == "open"
    assert dp.list_breaches(store, status="closed", as_of="2026-03-31") == []

    april = dp.data_protection_report(store, as_of="2026-04-30")["totals"]
    assert april["requests"] == 2 and april["open_requests"] == 1
    assert april["completed_requests"] == 1 and april["median_completion_days"] == 39
    assert april["breaches"] == 2 and april["open_breaches"] == 1
    assert april["regulator_overdue"] == 1 and april["people_affected_open"] == 7
    assert april["open_breach_actions"] == 0
