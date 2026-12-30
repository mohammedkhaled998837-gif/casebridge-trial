"""Fume cupboards: containment tests derive isolation and due dates.

Operations only. Each cupboard states its sash width and minimum
face velocity; the next test due date derives from the last recorded
test, never typed. A failed outcome, face velocity below the stated
floor, a failed sash alarm or failed smoke containment takes the
cupboard out of service until a later passing test returns it; a
failed flow monitor keeps it in use but is reported, because the
operator then has no continuous warning. Location and defects
detail never appear in reports."""

from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_fume_cupboards_autoclaves import SPECS


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["velocity_low"] = bool(
        latest
        and active
        and int(latest["face_velocity_cm_s"]) < int(item["min_face_velocity_cm_s"])
    )
    item["alarm_failed"] = bool(latest and active and not int(latest["sash_alarm_ok"]))
    item["containment_failed"] = bool(latest and active and not int(latest["containment_ok"]))
    item["monitor_faulty"] = bool(latest and active and not int(latest["flow_monitor_ok"]))


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        derived=_derived,
        record_rules=(
            "face_velocity_cm_s>=min_face_velocity_cm_s | a pass requires face velocity at or "
            "above the stated floor\n"
            "flag:sash_alarm_ok flag:containment_ok flag:flow_monitor_ok | a pass requires sash "
            "alarm, containment and flow monitor sound\n"
        ),
        sound_rules=(
            "face_velocity_cm_s>=min_face_velocity_cm_s flag:sash_alarm_ok flag:containment_ok"
        ),
        entry_keys=tuple(
            "cupboard_id code status sash_width_mm min_face_velocity_cm_s last_test_on "
            "next_test_due_on test_overdue latest_outcome latest_face_velocity_cm_s "
            "velocity_low alarm_failed containment_failed monitor_faulty tests".split()
        ),
        buckets=(
            ("velocity_low", None),
            ("alarm_failed", None),
            ("containment_failed", None),
            ("monitor_faulty", None),
        ),
        aggregate=(
            "available_sash_width_mm",
            lambda _entries, in_use: sum(int(e["sash_width_mm"]) for e in in_use),
            "before_due",
        ),
    ),
)
