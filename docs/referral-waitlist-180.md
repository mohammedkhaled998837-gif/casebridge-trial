# Referral / waitlist / capacity breaker (task 180)

Base main 81035bd (2272 commits). Probe exit 0, November 2026 data,
hand totals: attorney capacity 1, open matters led 1; waitlist scores
Dina 20 / Elias 110 / Farah 40 at enqueue, +2 aging next day;
referrals total 3.

Passed: capacity enforced on accept (2nd/3rd accept refused
"staff 1 is at capacity (1/1)"), accept_offer with full lead refused,
offer order by score (emergency first), 4th offer with none waiting
refused by name.

Defects:
1. No screen path at all: grep waitlist|referral in screen.py = 0.
   A screen-only clinic cannot waitlist, offer, refer, or follow up.
2. Offers ignore capacity: offer_next offered all 3 housing entries
   while the only attorney was already 1/1 full; no capacity input,
   so places are promised the clinic cannot serve, then accept_offer
   refuses. Offer expiry default valid_days=7 invented in code.
3. Queue/date nonsense accepted: housing intake enqueued into the
   immigration queue, enqueued_on 2027-01-01, then offered
   2026-11-05 (before enqueue) successfully.
4. Removed entry is a dead end: re-enqueue after removal refused
   "already on the waitlist (entry 5, removed)" forever.
5. Referral declined is a dead end: intake stays "referred";
   accept, waitlist and re-screen all refuse, so a person the
   partner declined can never return to the clinic queue.
6. Duplicate referrals: same intake referred twice to two orgs,
   both "sent", no warning; free-text organisation with no partner
   record accepted ("Totally Made Up Ltd").
7. Triage weights invented in code with no clinic choice or source:
   URGENCY_POINTS 10/30/60/100, aging 2/day cap 90, eligibility
   +10/0/-20 (waitlist.py:23-26) decide who is offered first.
8. Waitlist/referral follow-ups absent from attention report
   (attention.py has no waitlist/referral lines): expiring offers
   and referral follow_up_on never surface at end of day.
