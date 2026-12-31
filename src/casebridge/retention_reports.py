"""Retention posture report and schedule CSV export."""

import csv
import io
import os
from datetime import date, timedelta

from . import helpers, validation
from .entries import Record
from .retention import list_items, list_policies
from .store import Store


def retention_report(store: Store, *, as_of: object = None, within_days: int) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    within_days = validation.require_int(within_days, "within_days", minimum=0, maximum=3650)
    horizon = (day + timedelta(days=within_days)).isoformat()
    items = list_items(store, as_of=day)
    by_status = helpers.group_entries(items, "status")
    by_type = helpers.group_entries(items, "record_type")
    due = [i for i in items if i["due"] and not i["legal_hold"]]
    held = [i for i in items if i["legal_hold"]]
    return {
        "as_of": day.isoformat(),
        "within_days": within_days,
        "policies": list_policies(store),
        "by_status": by_status,
        "by_record_type": by_type,
        "due_now": [
            helpers.project(i, "id record_type entity_id entity_label retain_until policy_action")
            for i in due
        ],
        # The window is a lookahead warning, not an action list: an
        # item on legal hold still counts here so its approaching
        # retain-until date is not lost, while due_now above stays
        # the list that may actually be acted on.
        "due_within_window": sum(
            1
            for i in items
            if i["status"] in ("retained", "archived")
            and not (i["status"] == "archived" and i["policy_action"] == "archive")
            and day.isoformat() < i["retain_until"] <= horizon
        ),
        "on_legal_hold": [
            helpers.project(i, "id record_type entity_id hold_reason hold_placed_on retain_until")
            for i in held
        ],
        "destroyed": by_status.get("destroyed", 0),
    }


def write_retention_csv(
    store: Store, path: str, *, as_of: object = None, due_only: bool = False
) -> Record:
    """Export the retention schedule as CSV (0600).

    Entity labels are included for the records officer's working
    list, so the file is owner-only like other exports. Held items
    are marked and, with ``due_only``, excluded from the due list
    exactly as in the report.
    """
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    items = list_items(store, as_of=day)
    if due_only:
        items = [i for i in items if i["due"] and not i["legal_hold"]]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "record_type",
            "entity_id",
            "entity_label",
            "trigger_on",
            "retain_until",
            "status",
            "legal_hold",
            "policy_action",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item["id"],
                item["record_type"],
                item["entity_id"],
                item["entity_label"],
                item["trigger_on"],
                item["retain_until"],
                item["status"],
                int(item["legal_hold"]),
                item["policy_action"],
            ]
        )
    fd = helpers.open_private_file(path)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write(buffer.getvalue())
    return {"path": path, "rows": len(items), "due_only": due_only}
