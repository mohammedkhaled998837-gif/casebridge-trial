"""Kitchen fridges and freezers: temperature logs judged by unit.

Operations only. Each unit states its maximum temperature (no kind default is assumed); a log
above it is warm and requires an action record. Two warm logs in a
row quarantine the unit until a log at or below the maximum returns
it to use. Location and action detail never appear in reports.
"""

from datetime import date

from . import entries, helpers
from .equipment_engine import LifecycleHooks, install
from .equipment_specs_lifts_boilers import SPECS
from .errors import ValidationError

KINDS = ("fridge", "freezer")
STATUSES = SPECS[2].statuses
WARM_LOGS_TO_QUARANTINE = 2


def _derived_early(item: entries.Record) -> None:
    item["target_max_c"] = int(item["target_max_c_x10"]) / 10


def _derived_pre_due(item: entries.Record, latest: entries.Record | None, day: date) -> None:
    item["latest_temp_c"] = int(latest["temp_c_x10"]) / 10 if latest else None
    item["latest_logged_on"] = latest["recorded_on"] if latest else None
    item["latest_warm"] = bool(latest and int(latest["temp_c_x10"]) > int(item["target_max_c_x10"]))


def _derived_late(item: entries.Record, conn: entries.Conn) -> None:
    item["warm_logs"] = helpers.row_count(
        conn,
        "fridge_logs WHERE fridge_id = ? AND temp_c_x10 > ?",
        (item["id"], int(item["target_max_c_x10"])),
    )


def _record_checks_detail(
    row: entries.Row, values: entries.Counts, flags: dict[str, bool], outcome: str, detail_text: str
) -> None:
    if values["temp_c_x10"] > int(row["target_max_c_x10"]) and not detail_text:
        raise ValidationError("a warm log requires an action record")


def _post_insert(
    conn: entries.Conn,
    item_id: int,
    row: entries.Row,
    values: entries.Counts,
    flags: dict[str, bool],
    outcome: str,
) -> str:
    recent = conn.execute(
        "SELECT temp_c_x10 FROM fridge_logs WHERE fridge_id = ?"
        " ORDER BY recorded_on DESC, id DESC LIMIT ?",
        (item_id, WARM_LOGS_TO_QUARANTINE),
    ).fetchall()
    consecutive_warm = len(recent) == WARM_LOGS_TO_QUARANTINE and all(
        int(r[0]) > int(row["target_max_c_x10"]) for r in recent
    )
    return "quarantined" if consecutive_warm else "in_use"


def _audit_value(
    row: entries.Row, values: entries.Counts, flags: dict[str, bool], outcome: str
) -> str:
    return "warm" if values["temp_c_x10"] > int(row["target_max_c_x10"]) else "ok"


def _record_extra(
    item: entries.Record, values: entries.Counts, flags: dict[str, bool], outcome: str
) -> None:
    item["warm"] = values["temp_c_x10"] > int(item["target_max_c_x10"])
    item["temp_c"] = values["temp_c_x10"] / 10


def _event_extra(event: entries.Record, register: entries.Row) -> None:
    event["temp_c"] = int(event["temp_c_x10"]) / 10
    event["warm"] = int(event["temp_c_x10"]) > int(register["target_max_c_x10"])


install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        derived_early=_derived_early,
        derived_pre_due=_derived_pre_due,
        derived_late=_derived_late,
        record_checks_detail=_record_checks_detail,
        post_insert=_post_insert,
        audit_value=_audit_value,
        record_extra=_record_extra,
        event_extra=_event_extra,
        entry_keys=tuple(
            "fridge_id code kind status target_max_c latest_temp_c latest_logged_on "
            "latest_warm logs warm_logs".split()
        ),
        buckets=(
            ("warm_latest", lambda entry: entry["latest_warm"] and entry["status"] == "in_use"),
        ),
    ),
)
