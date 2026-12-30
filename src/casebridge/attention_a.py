"""Attention items for rounds 10-13, in round order."""

from datetime import date

from . import (
    absence,
    accreditation,
    assets,
    complaints,
    correspondence,
    cpd,
    data_protection,
    education,
    grant_milestones,
    insurance,
    journey,
    limitation,
    pathways,
    policies,
    probono,
    procurement_orders,
)
from .attention_common import ItemAdder
from .makers import attention_maker
from .store import Store


# Round 10: Round-10 attention items: education, pathways, journey, accreditation.
def _education_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    edu = education.education_report(store, as_of=day)
    for session in edu["overdue_open_sessions"]:
        add.medium(
            "education",
            f"education session '{session['title']}' still {session['status']}"
            f" after {str(session['starts_at'])[:10]}",
            session["id"],
        )
    for module in edu["modules_review_overdue"]:
        add.high(
            "education",
            f"education module '{module['title']}' review overdue since {module['review_due_on']}",
            module["id"],
        )
    if edu["totals"]["follow_ups_needed"]:
        add.low(
            "education",
            f"{edu['totals']['follow_ups_needed']} education attendee(s) asked for follow-up",
        )

    path = pathways.pathway_report(store, as_of=day)
    for pathway in path["review_overdue"]:
        add.medium(
            "pathways",
            f"pathway '{pathway['name']}' review overdue since {pathway['review_on']}",
            pathway["id"],
        )
    for use in path["stale_in_progress"]:
        add.medium(
            "pathways", f"pathway use {use['id']} in progress since {use['started_on']}", use["id"]
        )
    if path["uncovered_issue_areas"] and path["totals"]["active"]:
        add.low(
            "pathways",
            "no active referral pathway for: " + ", ".join(path["uncovered_issue_areas"]),
        )

    jour = journey.journey_report(store, as_of=day)
    for pain in jour["overdue_pain_points"]:
        severity = "high" if pain["severity"] in ("high", "critical") else "medium"
        add(
            severity,
            "journey",
            f"journey pain point overdue since {pain['due_on']}: {pain['title']}",
            pain["id"],
        )
    for journey_map in jour["maps_review_overdue"]:
        add.low(
            "journey",
            f"journey map '{journey_map['name']}' review overdue since {journey_map['review_on']}",
            journey_map["id"],
        )

    # No clinic partial-credit choice is on file for the attention
    # scan; it surfaces overdue/expiry facts only, readiness unassessed.
    accred = accreditation.accreditation_report(store, as_of=day, partial_credit_percent=None)
    for action in accred["overdue_actions"]:
        add.high(
            "accreditation",
            f"accreditation action overdue since {action['due_on']}: {action['title']}",
            action["id"],
        )
    for cycle in accred["expired_unmarked"]:
        add.high(
            "accreditation",
            f"accreditation '{cycle['title']}' expired {cycle['expires_on']} but still"
            f" marked {cycle['status']}",
            cycle["id"],
        )
    for cycle in accred["expiring_within_180d"]:
        add.medium(
            "accreditation",
            f"accreditation '{cycle['title']}' expires {cycle['expires_on']}",
            cycle["id"],
        )
    for cycle in accred["cycles"]:
        if (
            cycle["status"] in ("preparing", "self_assessment", "evidence_review")
            and cycle["mandatory_unmet"]
        ):
            add.low(
                "accreditation",
                f"accreditation '{cycle['title']}' {cycle['readiness_pct']}% ready with"
                f" {cycle['mandatory_unmet']} mandatory criterion/criteria unmet",
                cycle["cycle_id"],
            )


education_attention = attention_maker(_education_attention_body)


# Round 11: Round-11 attention items: probono, limitation diary, complaints, milestones.
def _complaints_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    # Stale offers are judged in the main attention report against
    # the clinic's attention window; here only capacity is assessed.
    panel = probono.probono_report(store, as_of=day, stale_offer_days=None)
    if panel["totals"]["active_members"] and panel["totals"]["free_capacity"] == 0:
        add.low("probono", "pro bono panel has no free capacity")

    diary = limitation.diary_report(store, as_of=day)
    for entry in diary["overdue"]:
        add.high(
            "limitation",
            f"limitation diary entry '{entry['label']}' key date {entry['key_date']}"
            " has passed and is still open",
            entry["id"],
        )
    for entry in diary["escalated"]:
        if entry["band"] != "overdue":
            add.high(
                "limitation",
                f"limitation diary entry '{entry['label']}' due {entry['key_date']}"
                " is inside its final warning window unacknowledged",
                entry["id"],
            )
    for entry in diary["critical"]:
        if not entry["escalated"]:
            add.medium(
                "limitation",
                f"limitation diary entry '{entry['label']}' due {entry['key_date']}"
                f" ({entry['days_remaining']} day(s) remaining)",
                entry["id"],
            )

    complaint_report = complaints.complaints_report(store, as_of=day)
    for complaint in complaint_report["response_overdue"]:
        add.high(
            "complaints",
            f"complaint {complaint['id']} response overdue since {complaint['response_due_on']}",
            complaint["id"],
        )
    for complaint in complaint_report["ack_overdue"]:
        if not complaint["response_overdue"]:
            add.medium(
                "complaints",
                f"complaint {complaint['id']} acknowledgement overdue since"
                f" {complaint['ack_due_on']}",
                complaint["id"],
            )
    for action in complaint_report["overdue_actions"]:
        add.medium(
            "complaints",
            f"complaint learning action overdue since {action['due_on']}: {action['title']}",
            action["id"],
        )
    if complaint_report["totals"]["unassigned_open"]:
        add.low(
            "complaints",
            f"{complaint_report['totals']['unassigned_open']} open complaint(s) have no handler",
        )

    milestone_report = grant_milestones.milestones_report(store, as_of=day)
    for milestone in milestone_report["overdue"]:
        add.high(
            "milestones",
            f"grant milestone '{milestone['title']}' overdue since {milestone['due_on']}",
            milestone["id"],
        )
    if milestone_report["totals"]["awaiting_verification"]:
        add.low(
            "milestones",
            f"{milestone_report['totals']['awaiting_verification']} grant milestone(s)"
            " awaiting verification",
        )
    if milestone_report["totals"]["blocked"]:
        add.medium(
            "milestones",
            f"{milestone_report['totals']['blocked']} grant milestone(s) blocked"
            " by an unverified dependency",
        )


complaints_attention = attention_maker(_complaints_attention_body)


# Round 12: Round-12 attention items: absence, correspondence, policies, procurement.
def _policies_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    absence_report = absence.absence_report(store, as_of=day)
    for entry in absence_report["uncovered"]:
        add(
            "high" if entry["phase"] == "current" else "medium",
            "absence",
            f"absence {entry['id']} ({entry['starts_on']}..{entry['ends_on']}) has no named cover",
            entry["id"],
        )
    for item in absence_report["overdue_handover_items"]:
        add.medium(
            "absence", f"handover item overdue since {item['due_on']}: {item['title']}", item["id"]
        )
    if absence_report["totals"]["requested"]:
        add.low(
            "absence",
            f"{absence_report['totals']['requested']} absence request(s) awaiting a decision",
        )

    corr = correspondence.correspondence_report(store, as_of=day)
    for item in corr["response_overdue"]:
        add.high(
            "correspondence",
            f"correspondence item {item['id']} response overdue since {item['response_due_on']}",
            item["id"],
        )
    if corr["totals"]["stale_unassigned_inbound"]:
        add.medium(
            "correspondence",
            f"{corr['totals']['stale_unassigned_inbound']} inbound item(s)"
            " unassigned for over 3 days",
        )

    policy_report = policies.policies_report(store, as_of=day)
    for policy in policy_report["review_overdue"]:
        add.high(
            "policies",
            f"policy {policy['code']} review overdue since {policy['review_due_on']}",
            policy["id"],
        )
    for policy in policy_report["review_due_soon"]:
        add.low(
            "policies",
            f"policy {policy['code']} review due {policy['review_due_on']}",
            policy["id"],
        )
    if policy_report["totals"]["active_with_outstanding_acknowledgements"]:
        add.low(
            "policies",
            f"{policy_report['totals']['active_with_outstanding_acknowledgements']}"
            " active policy(ies) have outstanding staff acknowledgements",
        )

    procurement = procurement_orders.procurement_report(store, as_of=day)
    for contract in procurement["notice_overdue"]:
        add.high(
            "procurement",
            f"contract '{contract['title']}' auto-renews and its notice deadline"
            f" {contract['notice_deadline_on']} has passed",
            contract["id"],
        )
    for invoice in procurement["overdue_invoices"]:
        add.medium(
            "procurement",
            f"supplier invoice {invoice['invoice_ref']} overdue since {invoice['due_on']}",
            invoice["id"],
        )
    if procurement["totals"]["orders_awaiting_approval"]:
        add.low(
            "procurement",
            f"{procurement['totals']['orders_awaiting_approval']}"
            " purchase order(s) awaiting approval",
        )


policies_attention = attention_maker(_policies_attention_body)


# Round 13: Round-13 attention items: CPD, assets, data protection, insurance.
def _assets_attention_body(store: Store, day: date, add: ItemAdder) -> None:
    cpd_report = cpd.cpd_report(store, as_of=day)
    for entry in cpd_report["unmet"]:
        if entry["period_over"]:
            add.high(
                "cpd",
                f"{entry['staff_name']} ended the {entry['role']} CPD period"
                f" {entry['remaining_minutes']} minutes short",
                int(entry["requirement_id"]),
            )
    if cpd_report["totals"]["pending_verification"]:
        add.low(
            "cpd",
            f"{cpd_report['totals']['pending_verification']} CPD activity(ies)"
            " awaiting verification",
        )
    for goal in cpd_report["overdue_goals"]:
        add.medium(
            "cpd", f"development goal overdue since {goal['due_on']}: {goal['title']}", goal["id"]
        )

    asset_report = assets.assets_report(store, as_of=day)
    for asset in asset_report["service_overdue"]:
        add.medium(
            "assets",
            f"asset {asset['tag']} service overdue since {asset['service_due_on']}",
            asset["id"],
        )
    for asset in asset_report["lost"]:
        add.high("assets", f"asset {asset['tag']} is recorded lost", asset["id"])
    for audit in asset_report["open_audits"]:
        if audit["overdue"]:
            add.medium(
                "assets",
                f"stocktake '{audit['title']}' overdue since {audit['due_on']}",
                audit["id"],
            )
        if audit["discrepancies"]:
            add.high(
                "assets",
                f"stocktake '{audit['title']}' has {len(audit['discrepancies'])}"
                " missing/damaged item(s)",
                audit["id"],
            )

    dp_report = data_protection.data_protection_report(store, as_of=day)
    for request in dp_report["overdue_requests"]:
        add.high(
            "data_protection",
            f"data request {request['reference']} overdue since {request['due_on']}",
            request["id"],
        )
    if dp_report["totals"]["requests_due_7d"]:
        add.medium(
            "data_protection",
            f"{dp_report['totals']['requests_due_7d']} data request(s) due within 7 days",
        )
    for breach in dp_report["regulator_overdue_breaches"]:
        add.high(
            "data_protection",
            f"breach {breach['reference']} regulator notification overdue"
            f" since {breach['regulator_due_on']}",
            breach["id"],
        )
    if dp_report["totals"]["overdue_breach_actions"]:
        add.medium(
            "data_protection",
            f"{dp_report['totals']['overdue_breach_actions']} breach action(s) overdue",
        )

    insurance_report = insurance.insurance_report(store, as_of=day)
    # Gaps only nag once the clinic uses the register at all; an empty
    # database is a fresh install, not three missing policies.
    if insurance_report["totals"]["policies"]:
        for cover in insurance_report["coverage_gaps"]:
            add.high("insurance", f"no active {cover} insurance cover")
    for policy in insurance_report["renewal_due"]:
        add.medium(
            "insurance",
            f"{policy['cover_type']} policy {policy['policy_ref']} renewal due"
            f" (ends {policy['ends_on']})",
            policy["id"],
        )
    for policy in insurance_report["expired_but_active"]:
        add.high(
            "insurance",
            f"{policy['cover_type']} policy {policy['policy_ref']} expired"
            f" {policy['ends_on']} but is still marked active",
            policy["id"],
        )
    for claim in insurance_report["stale_claims"]:
        add.low(
            "insurance",
            f"insurance claim {claim['claim_ref']} open for {claim['age_days']} days",
            claim["id"],
        )


assets_attention = attention_maker(_assets_attention_body)
