"""Clinic screen topic: waitlist."""

from typing import Any

from . import scheduling, waitlist
from .screen_common import _int_field, _picker


def page_waitlist(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    matter_picker_optional = _picker("matter_id", "Case", ctx["matter_options"], required=False)
    return f"""<h2 id="waitlist">Waiting list and referrals</h2>
<form method="post" action="/waitlist-enqueue"><input type="hidden" name="token" value="{token}">
<label>Request number <input name="intake_id" required></label>
<label>Added date <input name="enqueued_on" required></label>
<label>Aging points per day (clinic choice) <input name="aging_points_per_day" required></label>
<label>Aging cap days (clinic choice) <input name="aging_cap_days" required></label>
<label>Within-band points (clinic choice) <input name="eligibility_within_points" required></label>
<label>Borderline points (clinic choice)
<input name="eligibility_borderline_points" required></label>
<label>Over-band points (clinic choice) <input name="eligibility_over_points" required></label>
<label>Unassessed points (clinic choice)
<input name="eligibility_unassessed_points" required></label>
<label>Low urgency points (clinic choice) <input name="urgency_low_points" required></label>
<label>Normal urgency points (clinic choice) <input name="urgency_normal_points" required></label>
<label>High urgency points (clinic choice) <input name="urgency_high_points" required></label>
<label>Emergency urgency points (clinic choice)
<input name="urgency_emergency_points" required></label>
<button>Add to waiting list</button></form>
<form method="post" action="/waitlist-offer"><input type="hidden" name="token" value="{token}">
<label>Offer date <input name="offered_on" required></label>
<label>Offer valid days (clinic choice) <input name="valid_days" required></label>
<label>Places free <input name="places_available" required></label>
<label>Aging points per day (clinic choice) <input name="aging_points_per_day" required></label>
<label>Aging cap days (clinic choice) <input name="aging_cap_days" required></label>
<label>Within-band points (clinic choice) <input name="eligibility_within_points" required></label>
<label>Borderline points (clinic choice)
<input name="eligibility_borderline_points" required></label>
<label>Over-band points (clinic choice) <input name="eligibility_over_points" required></label>
<label>Unassessed points (clinic choice)
<input name="eligibility_unassessed_points" required></label>
<label>Low urgency points (clinic choice) <input name="urgency_low_points" required></label>
<label>Normal urgency points (clinic choice) <input name="urgency_normal_points" required></label>
<label>High urgency points (clinic choice) <input name="urgency_high_points" required></label>
<label>Emergency urgency points (clinic choice)
<input name="urgency_emergency_points" required></label>
<button>Offer place to next person</button></form>
<form method="post" action="/referral"><input type="hidden" name="token" value="{token}">
<label>Request number <input name="intake_id"></label>
{matter_picker_optional}
<label>Organisation <input name="organisation" required></label>
<label>Reason <input name="reason" required></label>
<label>Sent date <input name="sent_on" required></label>
<label>Follow-up <input name="follow_up_on"></label>
<button>Refer</button></form>
<form method="post" action="/referral-update"><input type="hidden" name="token" value="{token}">
<label>Referral number <input name="referral_id" required></label>
<label>Status <select name="status">
<option value="accepted">Accepted</option>
<option value="declined">Refused (back to queue)</option>
<option value="completed">Done</option></select></label>
<label>Result <input name="outcome"></label>
<button>Update referral</button></form>
"""


def handle_waitlist(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/waitlist-enqueue":
        result = waitlist.enqueue(
            screen.store,
            actor,
            intake_id=_int_field(form, "intake_id"),
            enqueued_on=form["enqueued_on"],
            aging_points_per_day=_int_field(form, "aging_points_per_day"),
            aging_cap_days=_int_field(form, "aging_cap_days"),
            eligibility_within_points=_int_field(form, "eligibility_within_points"),
            eligibility_borderline_points=_int_field(form, "eligibility_borderline_points"),
            eligibility_over_points=_int_field(form, "eligibility_over_points"),
            eligibility_unassessed_points=_int_field(form, "eligibility_unassessed_points"),
            urgency_low_points=_int_field(form, "urgency_low_points"),
            urgency_normal_points=_int_field(form, "urgency_normal_points"),
            urgency_high_points=_int_field(form, "urgency_high_points"),
            urgency_emergency_points=_int_field(form, "urgency_emergency_points"),
        )
        return f"waitlist entry={result['id']} queue={result['queue']}"
    if path == "/waitlist-offer":
        result = waitlist.offer_next(
            screen.store,
            actor,
            offered_on=form["offered_on"],
            valid_days=_int_field(form, "valid_days"),
            places_available=_int_field(form, "places_available"),
            aging_points_per_day=_int_field(form, "aging_points_per_day"),
            aging_cap_days=_int_field(form, "aging_cap_days"),
            eligibility_within_points=_int_field(form, "eligibility_within_points"),
            eligibility_borderline_points=_int_field(form, "eligibility_borderline_points"),
            eligibility_over_points=_int_field(form, "eligibility_over_points"),
            eligibility_unassessed_points=_int_field(form, "eligibility_unassessed_points"),
            urgency_low_points=_int_field(form, "urgency_low_points"),
            urgency_normal_points=_int_field(form, "urgency_normal_points"),
            urgency_high_points=_int_field(form, "urgency_high_points"),
            urgency_emergency_points=_int_field(form, "urgency_emergency_points"),
        )
        return f"offered entry={result['id']} expires={result['offer_expires_on']}"
    if path == "/referral":
        result = scheduling.add_referral(
            screen.store,
            actor,
            organisation=form["organisation"],
            reason=form["reason"],
            sent_on=form["sent_on"],
            intake_id=(_int_field(form, "intake_id") if form.get("intake_id") else None),
            matter_id=(_int_field(form, "matter_id") if form.get("matter_id") else None),
            follow_up_on=form.get("follow_up_on") or None,
        )
        return f"referral id={result['id']} status={result['status']}"
    if path == "/referral-update":
        result = scheduling.update_referral(
            screen.store,
            actor,
            _int_field(form, "referral_id"),
            status=form["status"],
            outcome=form.get("outcome", ""),
        )
        return f"referral id={result['id']} status={result['status']}"
    return None
