"""Fixed gas detectors: calibrations derive isolation and due dates.

Operations only. Each detector states its sensor count and alarm
threshold; the next calibration due date derives from the last
recorded calibration, never typed. A failed outcome, any failed
sensor, a failed alarm or span error above ten percent takes the
detector out of service until a later passing calibration returns
it; zero drift beyond five percent keeps it in use but is reported
so the next calibration is not left to drift further. Location and
defects detail never appear in reports."""

from . import helpers
from .entries import Counts, OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_gas_detectors_fire_dampers import SPECS
from .errors import ValidationError

GAS_TYPES = ("methane", "carbon_monoxide", "hydrogen_sulphide", "oxygen", "refrigerant", "other")
ZERO_DRIFT_LIMIT_PCT = 5
SPAN_ERROR_LIMIT_PCT = 10


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    helpers.latest_flags(
        item,
        latest,
        active,
        "drift_high:abs:zero_drift_pct>$ span_high:span_error_pct>$ "
        "sensors_untested:sensors_tested<sensor_count alarm_faulty:!alarm_ok",
        ZERO_DRIFT_LIMIT_PCT,
        SPAN_ERROR_LIMIT_PCT,
    )


def _metric_checks(values: Counts) -> None:
    if values["sensors_failed"] > values["sensors_tested"]:
        raise ValidationError("sensors_failed cannot exceed sensors_tested")


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        derived=_derived,
        metric_checks=_metric_checks,
        metric_checks_after=2,
        record_rules=(
            "sensors_tested>=sensor_count | a pass requires every sensor tested\n"
            "sensors_failed==0 flag:alarm_ok | a pass requires no failed sensor or alarm\n"
            f"abs:zero_drift_pct<={ZERO_DRIFT_LIMIT_PCT} | a pass requires zero drift within five "
            f"percent\n"
            f"span_error_pct<={SPAN_ERROR_LIMIT_PCT} | a pass requires span error within ten "
            f"percent\n"
        ),
        sound_rules=f"sensors_failed==0 flag:alarm_ok span_error_pct<={SPAN_ERROR_LIMIT_PCT}",
        entry_keys=tuple(
            "detector_id code gas_type status sensor_count alarm_threshold_pct_lel "
            "last_calibration_on next_calibration_due_on calibration_overdue "
            "latest_outcome latest_sensors_failed latest_zero_drift_pct "
            "latest_span_error_pct drift_high span_high sensors_untested alarm_faulty "
            "calibrations".split()
        ),
        buckets=(
            ("drift_high", None),
            ("span_high", None),
            ("sensors_untested", None),
            ("alarm_faulty", None),
        ),
    ),
)
