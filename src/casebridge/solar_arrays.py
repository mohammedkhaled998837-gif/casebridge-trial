"""Rooftop solar arrays: readings judge generation against expectation.

Operations only. Each reading states the generation expected for the
day alongside the generation measured; the verdict derives from the
ratio, never typed. An inverter fault, or generation below the
clinic-stated fault ratio, puts the array at fault until a later
healthy reading returns it. Generation below the clinic-stated
underperforming ratio is reported as underperforming while the array
keeps running. Location and
findings detail never appear in reports.
"""

from datetime import date, timedelta

from .entries import Conn, OptRecord, Record, Row
from .equipment_engine import LifecycleHooks, install
from .equipment_specs_generators_ev_chargers import SPECS

STATUSES = SPECS[3].statuses
STALE_READING_DAYS = 35


def _verdict(
    generation_x10: int, expected_x10: int, inverter_ok: bool, fault_pct: int, under_pct: int
) -> str:
    if not inverter_ok:
        return "fault"
    ratio_pct = generation_x10 * 100 // expected_x10
    if ratio_pct < fault_pct:
        return "fault"
    if ratio_pct < under_pct:
        return "underperforming"
    return "ok"


def _derived_early(item: Record) -> None:
    item["capacity_kwp"] = int(item["capacity_kwp_x10"]) / 10


def _derived_pre_due(item: Record, latest: OptRecord, day: date) -> None:
    last = item["last_reading_on"]
    item["reading_stale"] = bool(
        item["status"] != "decommissioned"
        and (
            last is None or date.fromisoformat(str(last)) < day - timedelta(days=STALE_READING_DAYS)
        )
    )


def _derived_latest(item: Record, latest: OptRecord) -> None:
    if latest:
        item["latest_verdict"] = _verdict(
            int(latest["generation_kwh_x10"]),
            int(latest["expected_kwh_x10"]),
            bool(latest["inverter_ok"]),
            int(item["fault_ratio_pct"]),
            int(item["underperforming_ratio_pct"]),
        )
        item["latest_generation_kwh"] = int(latest["generation_kwh_x10"]) / 10
        item["latest_expected_kwh"] = int(latest["expected_kwh_x10"]) / 10
        item["latest_ratio_pct"] = (
            int(latest["generation_kwh_x10"]) * 100 // int(latest["expected_kwh_x10"])
        )
    else:
        item["latest_verdict"] = None
        item["latest_generation_kwh"] = None
        item["latest_expected_kwh"] = None
        item["latest_ratio_pct"] = None


def _derived_late(item: Record, conn: Conn) -> None:
    total = conn.execute(
        "SELECT COALESCE(SUM(generation_kwh_x10), 0) FROM solar_readings WHERE array_id = ?",
        (item["id"],),
    ).fetchone()[0]
    item["total_generation_kwh"] = int(total) / 10


def _event_extra(event: Record, register: Row) -> None:
    event["verdict"] = _verdict(
        int(event["generation_kwh_x10"]),
        int(event["expected_kwh_x10"]),
        bool(event["inverter_ok"]),
        int(register["fault_ratio_pct"]),
        int(register["underperforming_ratio_pct"]),
    )
    event["generation_kwh"] = int(event["generation_kwh_x10"]) / 10


install(
    globals(),
    SPECS[3],
    LifecycleHooks(
        verdict=lambda values, flags, row: _verdict(
            values["generation_kwh_x10"],
            values["expected_kwh_x10"],
            flags["inverter_ok"],
            int(row["fault_ratio_pct"]),
            int(row["underperforming_ratio_pct"]),
        ),
        detail_required=lambda values, flags, outcome: outcome == "fault",
        detail_required_message="a fault reading requires a findings record",
        derived_early=_derived_early,
        derived_pre_due=_derived_pre_due,
        derived_latest=_derived_latest,
        derived_late=_derived_late,
        sound=lambda row, values, flags, outcome: outcome != "fault",
        event_extra=_event_extra,
        entry_keys=tuple(
            "array_id code status capacity_kwp panels last_reading_on reading_stale "
            "latest_verdict latest_ratio_pct total_generation_kwh readings".split()
        ),
        buckets=(
            (
                "underperforming",
                lambda entry: (
                    entry["latest_verdict"] == "underperforming" and entry["status"] == "in_use"
                ),
            ),
        ),
        aggregates=(
            (
                "total_generation_kwh",
                lambda entries, in_use: round(sum(e["total_generation_kwh"] for e in entries), 1),
            ),
            (
                "installed_kwp",
                lambda entries, in_use: round(
                    sum(e["capacity_kwp"] for e in entries if e["status"] != "decommissioned"), 1
                ),
            ),
        ),
    ),
)
