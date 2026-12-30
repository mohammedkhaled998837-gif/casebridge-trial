"""Attention items for rounds 14-17, in round order."""

from datetime import date, timedelta

from . import (
    appraisals,
    backups,
    disbursements,
    donations,
    it_access,
    onboarding,
    original_documents,
    petty_cash,
    rooms,
    rota,
    safety,
    site_keys,
    supplies,
    timesheets,
    training_bookings,
)
from .attention_common import ItemAdder
from .makers import attention_maker
from .store import Store


# Round 14: Round-14 attention items: donations, timesheets, disbursements, IT.
def _finance_ops_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    # No clinic thank target is on file for the attention scan, so
    # unthanked gifts surface as a count, never as overdue against
    # an invented number of days.
    donation_report = donations.donations_report(store, as_of=day, thank_target_days=None)
    for appeal in donation_report["appeals"]:
        if appeal["overdue_open"]:
            add.medium(
                "donations",
                f"appeal {appeal['code']} ended {appeal['ends_on']} but is still open",
                int(appeal["id"]),
            )
    if donation_report["totals"]["unthanked"]:
        add.low("donations", f"{donation_report['totals']['unthanked']} donation(s) unthanked")
    for pledge in donation_report["overdue_pledges"]:
        add.medium(
            "donations",
            f"pledge instalment {pledge['days_overdue']} day(s) overdue"
            f" (due {pledge['next_due_on']})",
            int(pledge["id"]),
        )
    if donation_report["pending_donations"]:
        add.low(
            "donations", f"{len(donation_report['pending_donations'])} donation(s) still pending"
        )

    # Last completed week: sheets still awaiting a decision, and staff
    # with no sheet at all once the week has ended.
    last_week = day - timedelta(days=day.weekday() + 7)
    sheet_report = timesheets.timesheets_report(store, week_start_on=last_week, as_of=day)
    for sheet in sheet_report["awaiting_decision"]:
        add.medium(
            "timesheets",
            f"{sheet['staff_name']}'s timesheet for week {last_week} awaits a decision",
            int(sheet["id"]),
        )
    if sheet_report["totals"]["missing_timesheets"] and sheet_report["totals"]["timesheets"]:
        add.low(
            "timesheets",
            f"{sheet_report['totals']['missing_timesheets']} staff have no timesheet"
            f" for week {last_week}",
        )

    disb_report = disbursements.disbursements_report(store, as_of=day)
    if disb_report["totals"]["awaiting_decision"]:
        add.medium(
            "disbursements",
            f"{disb_report['totals']['awaiting_decision']} disbursement(s) awaiting a decision",
        )
    for item in disb_report["approved_unpaid"]:
        if int(item["awaiting_payment_days"]) > 14:
            add.medium(
                "disbursements",
                f"approved disbursement unpaid for {item['awaiting_payment_days']} days",
                int(item["id"]),
            )
    for item in disb_report["recovery_overdue"]:
        add.high(
            "disbursements",
            f"disbursement recovery overdue since {item['recovery_due_on']}"
            f" ({item['outstanding_cents']} cents outstanding)",
            int(item["id"]),
        )
    if disb_report["totals"]["expense_stale"]:
        add.medium(
            "disbursements",
            f"{disb_report['totals']['expense_stale']} client expense claim(s)"
            " undecided for over 14 days",
        )

    # No clinic renewal window is on file for the attention scan, so
    # only an overdue licence (a fact) surfaces, never due-soon
    # against an invented number of days.
    it_report = it_access.it_access_report(store, as_of=day, renewal_window_days=None)
    for system in it_report["renewal_due"]:
        if system["renewal_overdue"]:
            add.high(
                "it_access",
                f"{system['name']} licence renewal overdue ({system['licence_renewal_on']})",
                int(system["id"]),
            )
    for system in it_report["review_overdue"]:
        if not system["open_reviews"]:
            add.medium(
                "it_access",
                f"{system['name']} access review is overdue with none open",
                int(system["id"]),
            )
    for grant in it_report["inactive_staff_grants"]:
        add.high(
            "it_access",
            f"inactive staff member still holds {grant['access_level']} access"
            f" to {grant['system_name']}",
            int(grant["id"]),
        )
    if it_report["totals"]["expiry_overdue_grants"]:
        add.medium(
            "it_access",
            f"{it_report['totals']['expiry_overdue_grants']} access grant(s)"
            " past their expiry date",
        )
    for review in it_report["open_reviews"]:
        if review["overdue"]:
            add.high(
                "it_access",
                f"access review for {review['system_name']} overdue since {review['due_on']}",
                int(review["id"]),
            )


finance_ops_attention = attention_maker(_finance_ops_attention_body)


# Round 15: Round-15 attention items: rota, onboarding, safety, backups.
def _rota_safety_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    rota_report = rota.rota_report(store, as_of=day)
    for period in rota_report["gap_periods"]:
        add.high(
            "rota",
            f"published rota {period['code']} has {period['gap_days']} day(s) below required cover",
            int(period["id"]),
        )
    for period in rota_report["stale_drafts"]:
        add.medium(
            "rota",
            f"rota {period['code']} is still draft although it started {period['starts_on']}",
            int(period["id"]),
        )
    for swap in rota_report["pending_swaps"]:
        add.low(
            "rota",
            f"swap of shift on {swap['shift']['shift_date']} from"
            f" {swap['from_staff_name']} to {swap['to_staff_name']} awaits a decision",
            int(swap["id"]),
        )
    if not rota_report["current_periods"] and rota_report["totals"]["published"]:
        add.medium("rota", "no published rota covers today")

    onboarding_report = onboarding.onboarding_report(store, as_of=day)
    for case in onboarding_report["probation_overdue"]:
        add.high(
            "onboarding",
            f"{case['staff_name']}'s probation ended {case['probation_ends_on']}"
            " with onboarding still open",
            int(case["id"]),
        )
    for case in onboarding_report["probation_ending_soon"]:
        add.medium(
            "onboarding",
            f"{case['staff_name']}'s probation ends {case['probation_ends_on']}"
            f" ({case['mandatory_pending']} mandatory task(s) pending)",
            int(case["id"]),
        )
    if onboarding_report["totals"]["overdue_tasks"]:
        add.medium(
            "onboarding",
            f"{onboarding_report['totals']['overdue_tasks']} onboarding task(s) overdue",
        )
    for review in onboarding_report["overdue_reviews"]:
        add.medium(
            "onboarding",
            f"{review['kind']} probation review for {review['staff_name']}"
            f" overdue since {review['due_on']}",
            int(review["id"]),
        )

    # No clinic triage targets are on file for the attention scan,
    # so incidents awaiting investigation surface as a fact, never
    # as overdue against invented per-severity days.
    safety_report = safety.safety_report(
        store,
        as_of=day,
        critical_triage_days=None,
        high_triage_days=None,
        medium_triage_days=None,
        low_triage_days=None,
    )
    for incident in safety_report["open_incidents"]:
        if incident["investigator_staff_id"] is not None:
            continue
        add(
            "high" if incident["severity"] in ("high", "critical") else "medium",
            "safety",
            f"safety incident {incident['reference']} ({incident['severity']})"
            f" reported {incident['reported_on']} still awaits investigation",
            int(incident["id"]),
        )
    for incident in safety_report["external_outstanding"]:
        add.high(
            "safety",
            f"safety incident {incident['reference']} has an outstanding flagged external report",
            int(incident["id"]),
        )
    if safety_report["totals"]["overdue_actions"]:
        add.medium(
            "safety",
            f"{safety_report['totals']['overdue_actions']} safety corrective action(s) overdue",
        )

    backups_report = backups.backups_report(store, as_of=day, stale_after_days=None)
    # Never succeeded is a fact; stale itself is judged in the main
    # attention scan against the clinic's own attention window.
    for job in backups_report["jobs"]:
        if job["status"] == "active" and job["never_succeeded"]:
            add.high(
                "backups",
                f"backup job {job['code']} for {job['system_name']} has never succeeded",
                int(job["id"]),
            )
    for job in backups_report["failing_jobs"]:
        add.high(
            "backups",
            f"backup job {job['code']} has failed {job['failure_streak']} runs in a row",
            int(job["id"]),
        )
    # Restore-test due is its own fact, separate from staleness
    # (judged in the main scan); stale is None here, never a guard.
    for job in backups_report["restore_test_due"]:
        add.medium(
            "backups",
            f"backup job {job['code']} is due a restore test"
            f" (last passed {job['last_passed_restore_on'] or 'never'})",
            int(job["id"]),
        )
    for system in backups_report["uncovered_systems"]:
        add.medium(
            "backups", f"IT system {system['name']} has no active backup job", int(system["id"])
        )
    if backups_report["totals"]["unencrypted"]:
        add.low(
            "backups",
            f"{backups_report['totals']['unencrypted']} active backup job(s)"
            " are not marked encrypted",
        )


rota_safety_attention = attention_maker(_rota_safety_attention_body)


# Round 16: Round-16 attention items: rooms, appraisals, travel, keys.
def _rooms_travel_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    rooms_report = rooms.rooms_report(store, as_of=day)
    for meeting in rooms_report["non_confidential_client_meetings"]:
        add.high(
            "rooms",
            f"client meeting on {str(meeting['starts_at'])[:10]} is booked into"
            f" non-confidential room {meeting['room_code']}",
            int(meeting["id"]),
        )
    if rooms_report["totals"]["no_shows_in_window"] >= 3:
        add.low(
            "rooms",
            f"{rooms_report['totals']['no_shows_in_window']} room booking no-shows"
            f" in the last {rooms_report['window_days']} days",
        )

    appraisals_report = appraisals.appraisals_report(store, as_of=day)
    for cycle in appraisals_report["overdue_cycles"]:
        add.high(
            "appraisals",
            f"appraisal cycle {cycle['code']} was due {cycle['due_on']}"
            f" with {cycle['appraisal_count'] - cycle['completed']} appraisal(s) unfinished",
            int(cycle["id"]),
        )
    if appraisals_report["totals"]["staff_without_appraisal_open_cycles"]:
        add.medium(
            "appraisals",
            f"{appraisals_report['totals']['staff_without_appraisal_open_cycles']}"
            " active staff have no appraisal in an open cycle",
        )

    keys_report = site_keys.keys_report(store, as_of=day)
    for key in keys_report["lost"]:
        add.high(
            "keys", f"site key {key['code']} ({key['label']}) is recorded lost", int(key["id"])
        )
    for key in keys_report["overdue"]:
        add.medium(
            "keys",
            f"site key {key['code']} held by {key['holder_name']} is overdue for return",
            int(key["id"]),
        )
    for holder in keys_report["inactive_holders"]:
        add.high(
            "keys",
            f"inactive staff member {holder['staff_name']} still holds"
            f" {holder['keys_held']} site key(s)",
            int(holder["staff_id"]),
        )


rooms_travel_attention = attention_maker(_rooms_travel_attention_body)


# Round 17: Round-17 attention items: petty cash, supplies, training, originals.
def _training_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    # No clinic stale target reaches this builder, so age is not
    # assessed; only never-reconciled floats surface as a fact.
    petty = petty_cash.petty_report(store, as_of=day, reconcile_stale_days=None)
    for entry in petty["unresolved_variances"]:
        add.high(
            "petty_cash",
            f"petty float {entry['code']} has {entry['unresolved_variances']}"
            " unresolved reconciliation variance(s)",
            int(entry["float_id"]),
        )
    for entry in petty["stale_reconciliations"]:
        add.medium(
            "petty_cash",
            f"petty float {entry['code']} has never been reconciled",
            int(entry["float_id"]),
        )

    supply = supplies.supplies_report(store, as_of=day)
    for entry in supply["out_of_stock"]:
        add.medium(
            "supplies",
            f"supply item {entry['code']} ({entry['name']}) is out of stock",
            int(entry["item_id"]),
        )
    if supply["totals"]["below_reorder"] > supply["totals"]["out_of_stock"]:
        add.low(
            "supplies",
            f"{supply['totals']['below_reorder']} supply item(s) are at or below reorder level",
        )
    for entry in supply["unresolved_variances"]:
        add.medium(
            "supplies",
            f"supply item {entry['code']} has {entry['unresolved_variances']}"
            " unresolved count variance(s)",
            int(entry["item_id"]),
        )

    training = training_bookings.training_report(store, as_of=day)
    for entry in training["past_unresolved"]:
        add.medium(
            "training",
            f"training course {entry['code']} ended {entry['ends_on']} with unresolved bookings",
            int(entry["course_id"]),
        )
    if training["totals"]["waitlisted"]:
        add.low(
            "training",
            f"{training['totals']['waitlisted']} staff are waitlisted for training courses",
        )

    originals = original_documents.originals_report(store, as_of=day)
    for entry in originals["lost"]:
        add.high(
            "originals",
            f"original document {entry['reference']} ({entry['kind']}) is recorded lost",
            int(entry["document_id"]),
        )
    for entry in originals["overdue_returns"]:
        add.high(
            "originals",
            f"original document {entry['reference']} ({entry['kind']}) was due back"
            f" {entry['due_return_on']} ({entry['days_overdue']} days overdue)",
            int(entry["document_id"]),
        )
    if originals["totals"]["long_held"]:
        add.low(
            "originals",
            f"{originals['totals']['long_held']} original document(s) held over 90 days",
        )


training_attention = attention_maker(_training_attention_body)
