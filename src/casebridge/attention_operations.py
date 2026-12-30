"""Attention operations section (split from attention)."""

from datetime import date

from . import (
    annual_pack,
    backups,
    equality,
    funder_packs,
    involvement_actions,
    language_materials,
    partnerships,
    probono,
    records_log,
    recruitment_checks,
    supervision,
)
from .attention_common import ItemAdder
from .settings import UserChoiceSettings
from .store import Store

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def add_operations_attention(
    store: Store, day: date, choices: UserChoiceSettings, add: ItemAdder
) -> None:
    part = partnerships.partnership_report(store, as_of=day)
    for entry in part["mous"]:
        if entry["expiring_soon"]:
            add.medium(
                "partnerships", f"MOU '{entry['title']}' ends {entry['ends_on']}", int(entry["id"])
            )
        if entry["review_overdue"]:
            add.medium(
                "partnerships",
                f"MOU '{entry['title']}' review overdue since {entry['review_on']}",
                int(entry["id"]),
            )
        if entry["protocols_review_overdue"]:
            add.low(
                "partnerships",
                f"{len(entry['protocols_review_overdue'])} joint protocol(s) review"
                f" overdue on MOU '{entry['title']}'",
                int(entry["id"]),
            )
        if entry["overdue_commitments"]:
            add.medium(
                "partnerships",
                f"{entry['overdue_commitments']} overdue commitment(s) on MOU '{entry['title']}'",
                int(entry["id"]),
            )

    involvement = involvement_actions.involvement_report(
        store, as_of=day, unanswered_target_days=choices.attention_within_days
    )
    for panel in involvement["panels"]:
        if panel["meeting_overdue"]:
            add.medium(
                "involvement",
                f"panel '{panel['name']}' meeting overdue since {panel['next_meeting_due_on']}",
                int(panel["id"]),
            )
        for rec in panel["overdue_recommendations"]:
            add.high(
                "involvement",
                f"panel recommendation overdue since {rec['due_on']}: {rec['title']}",
                int(rec["id"]),
            )
        for rec in panel["unanswered_recommendations"]:
            add.medium(
                "involvement",
                f"panel recommendation unanswered {rec['unanswered_days']} days: {rec['title']}",
                int(rec["id"]),
            )

    # Stale pro bono offers are judged against the clinic's own
    # attention window; no stale target is invented here.
    panel = probono.probono_report(store, as_of=day, stale_offer_days=choices.attention_within_days)
    for placement in panel["stale_offers"]:
        add.medium(
            "probono",
            f"pro bono offer {placement['id']} unanswered since {placement['offered_on']}",
            int(placement["id"]),
        )

    # Backup staleness is judged against the clinic's own attention
    # window; never-succeeded jobs surface in the registry builders.
    backup_panel = backups.backups_report(
        store, as_of=day, stale_after_days=choices.attention_within_days
    )
    for job in backup_panel["stale_jobs"]:
        if not job["never_succeeded"]:
            add.high(
                "backups",
                f"backup job {job['code']} for {job['system_name']} is stale"
                f" (last success {job['last_success_on']})",
                int(job["id"]),
            )

    recruitment = recruitment_checks.recruitment_report(
        store, as_of=day, stale_target_days=choices.attention_within_days
    )
    for app in recruitment["stale_applications"]:
        add.medium(
            "recruitment",
            f"application from {app['volunteer_name']} stale at {app['stage']}"
            f" for {app['days_in_stage']} days",
            int(app["id"]),
        )
    for check in recruitment["overdue_checks"]:
        add.high(
            "recruitment",
            f"{check['kind']} check overdue for {check['volunteer_name']} since {check['due_on']}",
            int(check["id"]),
        )
    for check in recruitment["checks_expiring_60d"]:
        add.low(
            "recruitment",
            f"{check['kind']} check for {check['volunteer_name']} expires {check['expires_on']}",
            int(check["id"]),
        )

    records = records_log.records_report(store, as_of=day)
    if records["schedule_review"]["review_overdue"]:
        add.medium(
            "records",
            "retention schedule review overdue since"
            f" {records['schedule_review']['next_review_on']}",
        )
    if records["due_items_not_in_batch"]:
        add.medium(
            "records",
            f"{records['due_items_not_in_batch']} retention item(s) due but not"
            " in a destruction batch",
        )

    annual = annual_pack.annual_overview(store, as_of=day)
    for annual_row in annual["reports"]:
        if annual_row["publication_overdue"]:
            add.medium(
                "annual",
                f"annual report {annual_row['year']} publication overdue since"
                f" {annual_row['publication_target_on']} ({annual_row['readiness_pct']}% ready)",
                int(annual_row["id"]),
            )

    equality_report = equality.equality_report(
        store, small_cell_threshold=choices.small_cell_threshold
    )
    for action in equality_report["overdue_actions"]:
        add.medium(
            "equality",
            f"equality action overdue since {action['due_on']}: {action['title']}",
            int(action["id"]),
        )
    for entry in equality_report["under_represented"]:
        add.low(
            "equality",
            f"{entry['dimension']}/{entry['category']} under-represented"
            f" (ratio {entry['representation_ratio']})",
        )

    language = language_materials.language_report(store, as_of=day)
    for gap in language["gaps"]:
        add.high(
            "language", f"no language cover for {gap['language']} ({gap['persons']} person(s))"
        )
    for material in language["materials_review_overdue"]:
        add.medium(
            "language",
            f"translated material '{material['title']}' ({material['language']})"
            f" review overdue since {material['review_due_on']}",
            int(material["id"]),
        )
    if language["requests"]["open"]:
        add.medium("language", f"{language['requests']['open']} language request(s) still open")

    supervision_report = supervision.supervision_report(store, as_of=day)
    for entry in supervision_report["overdue"]:
        add.high(
            "supervision",
            f"supervision overdue for {entry['supervisee_name']}"
            f" since {entry['next_due_on']} ({entry['days_overdue']} days)",
            int(entry["id"]),
        )
    for person in supervision_report["unsupervised_caseworkers"]:
        add.medium(
            "supervision",
            f"caseworker {person['name']} has no active supervision arrangement",
            int(person["id"]),
        )
    for action in supervision_report["overdue_actions"]:
        add.medium(
            "supervision",
            f"supervision action overdue since {action['due_on']}: {action['title']}",
            int(action["id"]),
        )

    funder = funder_packs.funder_pack_report(store, as_of=day)
    for pack in funder["overdue_packs"]:
        add.high(
            "funder",
            f"funder pack '{pack['title']}' overdue since {pack['due_on']}"
            f" ({pack['readiness_pct']}% ready)",
            int(pack["id"]),
        )
    for query in funder["overdue_queries"]:
        add.high(
            "funder",
            f"funder query overdue since {query['due_on']}: {query['question']}",
            int(query["id"]),
        )
    for pack in funder["ready_to_submit"]:
        add.low("funder", f"funder pack '{pack['title']}' is ready to submit", int(pack["id"]))
