"""Attention core section (split from attention)."""

from datetime import date, timedelta

from . import (
    digital,
    feedback,
    funding,
    governance,
    history,
    impact,
    interpreter_qa,
    outreach,
    premises,
    qa,
    retention,
    risks,
    safeguarding,
    strategy,
    travel,
    volunteers,
    wellbeing,
)
from .attention_common import ItemAdder
from .settings import UserChoiceSettings
from .store import Store

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def add_core_attention(
    store: Store, day: date, choices: UserChoiceSettings, add: ItemAdder
) -> None:
    for current in store.conn.execute(
        "SELECT i.id, i.status, i.created_at, i.conflict_status, i.conflict_note, p.full_name"
        " FROM intakes i"
        " JOIN persons p ON p.id = i.person_id WHERE i.received_on <= ? ORDER BY i.id",
        (day.isoformat(),),
    ).fetchall():
        row = dict(current)
        history.restore(store.conn, "intakes", row, day)
        if row["status"] != "conflict_pending" and not (
            row["status"] == "accepted" and row["conflict_status"] == "hit"
        ):
            continue
        add.high(
            "intakes",
            f"intake {row['id']} ({row['full_name']}) is {row['status']}"
            f" with a conflict hit; a supervisor must decide:"
            f" {row['conflict_note']}",
            int(row["id"]),
        )

    volunteer = volunteers.volunteer_report(store, as_of=day)
    for entry in volunteer["active_without_current_training"]:
        add.high(
            "volunteers",
            f"active volunteer {entry['full_name']} lacks current"
            f" {', '.join(entry['missing'])} training",
            int(entry["id"]),
        )
    for entry in volunteer["supervision_overdue"]:
        add.medium(
            "volunteers",
            f"supervision overdue for {entry['full_name']} (due {entry['due_on']})",
            int(entry["id"]),
        )
    for entry in volunteer["active_without_supervision"]:
        add.medium(
            "volunteers",
            f"active volunteer {entry['full_name']} has no supervision on record",
            int(entry["id"]),
        )
    for entry in volunteer["training_expiring_60d"]:
        if not entry["expired"]:
            add.low(
                "volunteers",
                f"{entry['kind']} training for {entry['full_name']} expires {entry['expires_on']}",
                int(entry["volunteer_id"]),
            )

    # Ending window is the clinic's attention window; no clinic
    # overspend margin is on file, so that flag is not assessed
    # here instead of inventing one.
    funding_report = funding.funding_report(
        store,
        as_of=day,
        overspend_margin_percent=None,
        ending_within_days=choices.attention_within_days,
    )
    for entry in funding_report["attention"]:
        severity = "high" if entry["issue"] == "reporting overdue" else "medium"
        add(
            severity,
            "funding",
            f"{entry['programme']} / {entry['funder']}: {entry['issue']}",
            int(entry["grant_id"]),
        )

    # Travel aging is judged against the clinic's own attention
    # window; no decision/payment target is invented here.
    travel_report = travel.travel_report(
        store,
        as_of=day,
        decision_target_days=choices.attention_within_days,
        payment_target_days=choices.attention_within_days,
    )
    for claim in travel_report["decision_overdue"]:
        add.medium(
            "travel",
            f"travel claim {claim['reference']} has awaited a decision"
            f" {claim['awaiting_decision_days']} days",
            int(claim["id"]),
        )
    for claim in travel_report["payment_overdue"]:
        add.medium(
            "travel",
            f"approved travel claim {claim['reference']} has awaited payment"
            f" {claim['awaiting_payment_days']} days",
            int(claim["id"]),
        )

    retention_report = retention.retention_report(
        store, as_of=day, within_days=choices.attention_within_days
    )
    for entry in retention_report["due_now"]:
        add.medium(
            "retention",
            f"{entry['record_type']} {entry['entity_id']} due for"
            f" {entry['policy_action'] or 'review'} since {entry['retain_until']}",
            int(entry["id"]),
        )
    for entry in retention_report["on_legal_hold"]:
        add.low(
            "retention",
            f"{entry['record_type']} {entry['entity_id']} on legal hold"
            f" since {entry['hold_placed_on']}: {entry['hold_reason']}",
            int(entry["id"]),
        )

    for survey in feedback.list_surveys(store, status="open"):
        closes = survey["closes_on"]
        if (
            closes
            and day.isoformat()
            <= closes
            <= (day + timedelta(days=choices.attention_within_days)).isoformat()
        ):
            target = int(survey["response_target"])
            if target and int(survey["response_count"]) < target:
                add.low(
                    "feedback",
                    f"survey '{survey['title']}' closes {closes} with"
                    f" {survey['response_count']}/{target} responses",
                    int(survey["id"]),
                )

    outreach_report = outreach.outreach_report(store, as_of=day)
    for entry in outreach_report["overdue_open"]:
        add.medium(
            "outreach",
            f"visit '{entry['title']}' at {entry['location_name']} still {entry['status']}"
            f" after {entry['starts_at']}",
            int(entry["id"]),
        )
    qa_report = qa.qa_report(store, as_of=day)
    for entry in qa_report["overdue_actions"]:
        add.high(
            "qa",
            f"corrective action overdue since {entry['due_on']}: {entry['description']}",
            int(entry["id"]),
        )
    for entry in qa_report["overdue_reviews"]:
        add.medium(
            "qa",
            f"QA review for matter {entry['matter_id']} scheduled {entry['scheduled_on']}"
            " not completed",
            int(entry["id"]),
        )
    sg = safeguarding.safeguarding_report(store, as_of=day)
    if sg["overdue_open"]:
        add.high(
            "safeguarding", f"{sg['overdue_open']} safeguarding incident(s) overdue (counts only)"
        )
    if sg["unassigned_open"]:
        add.high(
            "safeguarding", f"{sg['unassigned_open']} safeguarding incident(s) without an owner"
        )
    gov = governance.governance_report(store, as_of=day)
    for entry in gov["overdue_decisions"]:
        add.medium(
            "governance",
            f"board decision '{entry['title']}' overdue since {entry['due_on']}",
            int(entry["id"]),
        )
    for entry in gov["terms_expired"]:
        add.medium(
            "governance",
            f"board term expired for {entry['full_name']} ({entry['role']})",
            int(entry["id"]),
        )
    for entry in gov["minutes_not_approved"]:
        add.low("governance", f"minutes not approved for '{entry['title']}'", int(entry["id"]))

    risk = risks.risk_report(store, as_of=day)
    for entry in risk["overdue_reviews"]:
        add.medium(
            "risks",
            f"risk '{entry['title']}' review overdue since {entry['review_on']}",
            int(entry["id"]),
        )
    for entry in risk["overdue_actions"]:
        add.high(
            "risks",
            f"mitigation overdue since {entry['due_on']}: {entry['title']}",
            int(entry["id"]),
        )
    for entry in risk["open_risks"]:
        if (entry["residual_band"] or entry["inherent_band"]) == "extreme":
            add.high("risks", f"extreme risk open: {entry['title']}", int(entry["id"]))
    facilities = premises.facilities_report(store, as_of=day)
    for entry in facilities["overdue_checks"]:
        add.high(
            "premises",
            f"{entry['kind']} check overdue at {entry['premises_name']} since {entry['due_on']}",
            int(entry["id"]),
        )
    for entry in facilities["overdue_jobs"]:
        add.medium(
            "premises",
            f"maintenance overdue at {entry['premises_name']}: {entry['title']}",
            int(entry["id"]),
        )
    for entry in facilities["leases_ending_180d"]:
        add.low("premises", f"lease ends {entry['lease_end']} at {entry['name']}", int(entry["id"]))
    strat = strategy.strategy_report(store)
    for entry in strat["kpis"]:
        if entry["rag"] == "red":
            add.medium(
                "strategy",
                f"KPI '{entry['name']}' at {entry['attainment_pct']}% of target",
                int(entry["id"]),
            )
    for entry in digital.digital_report(store)["devices_out"]:
        add.low(
            "digital",
            f"device {entry['device_id']} still out from session {entry['session_id']}",
            int(entry["attendee_id"]),
        )

    for entry in wellbeing.caseload_counts(store):
        if entry["status"] == "overloaded":
            add.high(
                "wellbeing",
                f"{entry['name']} caseload {entry['open_matters']}/{entry['capacity']}"
                f" ({entry['load_pct']}%)",
                int(entry["staff_id"]),
            )
    imp = impact.impact_report(store)
    if imp["totals"]["unsupported_claims"]:
        add.low(
            "impact",
            f"{imp['totals']['unsupported_claims']} impact outcome(s) without"
            " measurement and evidence",
        )
    qa_report = interpreter_qa.qa_report(store, as_of=day, choices=choices)
    for entry in qa_report["credentials_expiring_within_attention_window"]:
        add.medium(
            "interpreter_qa",
            f"interpreter credential {entry['id']} ({entry['kind']}) expires {entry['expires_on']}",
            int(entry["id"]),
        )
    if qa_report["open_feedback_by_severity"].get("high"):
        add.high(
            "interpreter_qa",
            f"{qa_report['open_feedback_by_severity']['high']} open high-severity"
            " interpreter feedback item(s)",
        )
