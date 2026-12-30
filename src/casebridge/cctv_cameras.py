"""CCTV cameras: checks judge recording and retention against target.

Operations only. Each camera states its retention target and check
interval; the next check due date derives from the last recorded
check, never typed. A camera that is not recording, or whose image is
not clear, is at fault until a later clean check returns it. Observed
retention below the stated target is reported as short even while the
camera keeps recording. Location and findings detail never appear in
reports.
"""

from .entries import Counts, OptRecord, Record, Row
from .equipment_engine import LifecycleHooks, install
from .equipment_specs_generators_ev_chargers import SPECS

STATUSES = SPECS[2].statuses


def _verdict(recording_ok: bool, image_clear: bool, observed: int, target: int) -> str:
    if not recording_ok or not image_clear:
        return "fault"
    if observed < target:
        return "short_retention"
    return "ok"


def _derived_latest(item: Record, latest: OptRecord) -> None:
    if latest:
        item["latest_verdict"] = _verdict(
            bool(latest["recording_ok"]),
            bool(latest["image_clear"]),
            int(latest["retention_days_observed"]),
            int(item["retention_target_days"]),
        )
        item["latest_retention_days"] = int(latest["retention_days_observed"])
    else:
        item["latest_verdict"] = None
        item["latest_retention_days"] = None
    item["retention_short"] = bool(
        item["status"] != "retired" and item["latest_verdict"] == "short_retention"
    )


def _sound(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> bool:
    return flags["recording_ok"] and flags["image_clear"]


def _audit_value(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> str:
    return _verdict(
        flags["recording_ok"],
        flags["image_clear"],
        values["retention_days_observed"],
        int(row["retention_target_days"]),
    )


def _event_extra(event: Record, register: Row) -> None:
    event["verdict"] = _verdict(
        bool(event["recording_ok"]),
        bool(event["image_clear"]),
        int(event["retention_days_observed"]),
        int(register["retention_target_days"]),
    )


install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        detail_required=lambda values, flags, outcome: (
            not flags["recording_ok"] or not flags["image_clear"]
        ),
        detail_required_message="a fault check requires a findings record",
        derived_latest=_derived_latest,
        sound=_sound,
        audit_value=_audit_value,
        event_extra=_event_extra,
        entry_keys=tuple(
            "camera_id code status retention_target_days latest_retention_days "
            "latest_verdict retention_short last_check_on next_check_due_on check_overdue "
            "checks".split()
        ),
        buckets=(("retention_short", None),),
    ),
)
