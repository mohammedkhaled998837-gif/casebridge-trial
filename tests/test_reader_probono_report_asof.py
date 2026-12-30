"""Past-day pro bono report keeps that day's panel (money case 8).

Hand calculation: Priya joins 2026-01-15 with capacity 2. Her
placement is offered 2026-03-10, accepted 2026-03-12 and completed
2026-04-10 with 600 minutes. A second member joins 2026-04-05 and
is offered a placement 2026-04-20. A third placement for Priya is
offered 2026-03-01 and only accepted 2026-04-15.

So the 2026-03-31 report has 1 member, 1 active, 2 open placements
(the accepted one and the still-unanswered offer), 0 completed and
0 completed minutes, free capacity 0, and 1 stale offer (offered
2026-03-01, unanswered for 30 days against a 10-day target). The
2026-04-30 report has 2 members, 1 open placement (the April
offer), 1 completed with 600 minutes and free capacity 2.
"""

from casebridge import intakes, probono
from tests.conftest import ACTOR, make_matter


def test_probono_report_as_of_keeps_that_days_panel(clinic):
    store = clinic["store"]
    lead = intakes.add_staff(
        store, ACTOR, name="Lead Counsel", role="attorney", languages="en", capacity=20
    )
    clinic = dict(clinic, attorney=lead)
    _, _, matter = make_matter(clinic)
    _, _, matter2 = make_matter(clinic, name="Jo Kim")
    _, _, matter3 = make_matter(clinic, name="Ana Fox")
    member = probono.add_member(
        store,
        ACTOR,
        full_name="Priya Shah",
        issue_areas="housing,family",
        languages="en",
        capacity=2,
        joined_on="2026-01-15",
    )
    stale = probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter3["id"], offered_on="2026-03-01"
    )
    placement = probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on="2026-03-10"
    )
    probono.resolve_placement(store, ACTOR, placement["id"], to_status="accepted", on="2026-03-12")
    probono.resolve_placement(
        store, ACTOR, placement["id"], to_status="completed", on="2026-04-10", hours_minutes=600
    )
    probono.resolve_placement(store, ACTOR, stale["id"], to_status="accepted", on="2026-04-15")
    late = probono.add_member(
        store,
        ACTOR,
        full_name="Late Joiner",
        issue_areas="housing",
        languages="en",
        capacity=1,
        joined_on="2026-04-05",
    )
    probono.offer_placement(
        store, ACTOR, member_id=late["id"], matter_id=matter2["id"], offered_on="2026-04-20"
    )

    march = probono.probono_report(store, as_of="2026-03-31", stale_offer_days=10)
    assert march["totals"] == {
        "members": 1,
        "active_members": 1,
        "free_capacity": 0,
        "open_placements": 2,
        "completed_placements": 0,
        "completed_hours_minutes": 0,
        "stale_offers": 1,
    }
    assert [m["full_name"] for m in march["members"]] == ["Priya Shah"]
    assert march["members"][0]["placement_counts"] == {
        "offered": 1,
        "accepted": 1,
        "declined": 0,
        "completed": 0,
        "withdrawn": 0,
    }
    assert [s["id"] for s in march["stale_offers"]] == [stale["id"]]
    assert march["stale_offers"][0]["status"] == "offered"

    april = probono.probono_report(store, as_of="2026-04-30", stale_offer_days=10)
    assert april["totals"]["members"] == 2
    assert april["totals"]["open_placements"] == 2
    assert april["totals"]["completed_placements"] == 1
    assert april["totals"]["completed_hours_minutes"] == 600
    assert april["totals"]["free_capacity"] == 1
    assert april["totals"]["stale_offers"] == 0
