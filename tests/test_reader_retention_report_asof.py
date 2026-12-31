"""A past-day retention report stands on that day.

Hand numbers: policy keeps a closed matter 1 month. Matter A closed
2026-03-02 (retain until 2026-04-02), matter B closed 2026-03-05
(retain until 2026-04-05). The 31 March report is 2 retained, 0 due,
0 on legal hold, 0 destroyed. In April A goes on legal hold on the
3rd and is released on the 15th, B is archived on the 4th and
destroyed on the 10th, and matter C closes on the 20th. None of that
may move March: it stays 2 retained, 0 held, 0 destroyed. On
10 April A is still held and B is destroyed; on 30 April the report
is 2 retained (A and C), 1 destroyed, 0 held.
"""

from casebridge import matters, retention
from tests.conftest import ACTOR, make_matter


def _closed(clinic, name, closed_on):
    _, _, matter = make_matter(clinic, name=name)
    matters.close_matter(
        clinic["store"],
        ACTOR,
        matter["id"],
        closed_on=closed_on,
        reason="work complete",
        force_reason="documents settled verbally",
        outcome_code="advice_only",
    )
    return matter


def test_retention_report_stands_on_its_day(clinic):
    store = clinic["store"]
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    _closed(clinic, "Ann A", "2026-03-02")
    _closed(clinic, "Bob B", "2026-03-05")
    retention.generate_schedule(store, ACTOR)

    march = retention.retention_report(store, as_of="2026-03-31", within_days=30)
    assert march["by_status"] == {"retained": 2}
    assert march["due_now"] == []
    assert march["on_legal_hold"] == []
    assert march["destroyed"] == 0

    items = retention.list_items(store, record_type="matter", as_of="2026-03-31")
    item_a, item_b = items[0], items[1]
    retention.place_hold(
        store,
        ACTOR,
        item_a["id"],
        reason="audit request",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-04-03",
    )
    retention.archive_item(store, ACTOR, item_b["id"], archived_on="2026-04-04")
    retention.destroy_item(
        store,
        ACTOR,
        item_b["id"],
        destroyed_on="2026-04-10",
        method="shredded",
        approved_by=clinic["supervisor"]["id"],
    )
    retention.release_hold(
        store, ACTOR, item_a["id"], reason="audit done", released_on="2026-04-15"
    )
    _closed(clinic, "Cat C", "2026-04-20")
    retention.generate_schedule(store, ACTOR)

    march_again = retention.retention_report(store, as_of="2026-03-31", within_days=30)
    assert march_again["by_status"] == {"retained": 2}
    assert march_again["due_now"] == []
    assert march_again["on_legal_hold"] == []
    assert march_again["destroyed"] == 0

    april_10 = retention.retention_report(store, as_of="2026-04-10", within_days=30)
    assert april_10["by_status"] == {"retained": 1, "destroyed": 1}
    assert len(april_10["on_legal_hold"]) == 1
    assert april_10["destroyed"] == 1

    april_30 = retention.retention_report(store, as_of="2026-04-30", within_days=30)
    assert april_30["by_status"] == {"retained": 2, "destroyed": 1}
    assert april_30["on_legal_hold"] == []
    assert april_30["destroyed"] == 1


def test_held_item_still_counts_in_due_window(clinic):
    """A legal hold must not hide an approaching retain-until date.

    Hand calculation: matter closed 2026-03-10, kept 6 months, so
    retain until 2026-09-10. On hold from 2026-05-01 to 2026-10-02.
    The 2026-09-01 report (30-day window to 2026-10-01) counts it
    due within the window even though it is held and not due now.
    """
    store = clinic["store"]
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=6, action="destroy")
    _closed(clinic, "Held Hana", "2026-03-10")
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter")[0]
    assert item["retain_until"] == "2026-09-10"
    retention.archive_item(store, ACTOR, item["id"], archived_on="2026-04-01")
    retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="court order",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-05-01",
    )
    retention.release_hold(
        store, ACTOR, item["id"], reason="order lifted", released_on="2026-10-02"
    )
    before = retention.retention_report(store, as_of="2026-09-01", within_days=30)
    assert before["due_within_window"] == 1
    assert len(before["on_legal_hold"]) == 1
    assert before["due_now"] == []
