"""Indoor air quality: CO2 monitors and readings judged by band.

Operations only. Each reading's band is derived from the measured
CO2 level against stated thresholds, never typed in: good up to
800ppm, fair to 1000, poor to 1500, very poor above. A poor or very
poor reading requires a recorded ventilation action. Calibration due
dates are derived from the stated interval. Room detail never
appears in reports.
"""

from datetime import date

from . import helpers, history, listing, national, validation
from .audit_tail import audited
from .entries import Conn, Record, derive_due
from .errors import RuleError, StateError, ValidationError
from .store import Store

STATUSES = ("in_use", "out_of_service", "retired")
BANDS = ("good", "fair", "poor", "very_poor")


def band_for(co2_ppm: int) -> str | None:
    country = national.selected()
    if country is None:
        return None
    if co2_ppm <= 800:
        return "good"
    if co2_ppm <= 1000:
        return "fair"
    if co2_ppm <= country.co2_action_ppm:
        return "poor"
    return "very_poor"


def _monitor_flags(conn: Conn, monitor: Record, day: date, monitor_id: int) -> None:
    history.restore(conn, "air_monitors", monitor, day)
    derive_due(
        monitor,
        day,
        "last_calibrated_on calibration_interval_days calibration_due_on calibration_overdue",
        active=("in_use",),
    )
    latest = conn.execute(
        "SELECT co2_ppm, recorded_on FROM air_readings WHERE monitor_id = ?"
        " AND recorded_on <= ? ORDER BY recorded_on DESC, id DESC LIMIT 1",
        (monitor_id, day.isoformat()),
    ).fetchone()
    monitor["latest_co2_ppm"] = int(latest["co2_ppm"]) if latest else None
    monitor["latest_band"] = band_for(int(latest["co2_ppm"])) if latest else None
    monitor["latest_reading_on"] = str(latest["recorded_on"]) if latest else None
    monitor["readings"] = helpers.row_count(
        conn,
        "air_readings WHERE monitor_id = ? AND recorded_on <= ?",
        (monitor_id, day.isoformat()),
    )


monitor_detail = listing.detail_maker("air_monitors", _monitor_flags, id_name="monitor_id")


def add_monitor(
    store: Store,
    actor: str,
    *,
    code: str,
    premises_id: int | None = None,
    room_detail: str = "",
    calibration_interval_days: int = 365,
    last_calibrated_on: object = None,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    calibration_interval_days = validation.require_int(
        calibration_interval_days, "calibration_interval_days", 30, 1825
    )
    last = validation.optional_date(last_calibrated_on, "last_calibrated_on")
    if last is not None:
        validation.require_not_future(last, "last_calibrated_on")
    room_detail = validation.optional_text(room_detail, "room_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM air_monitors WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"air monitor {code} already exists")
        monitor_id = helpers.insert_audited(
            conn,
            actor,
            "air_monitors",
            "air_monitor.add",
            code=code,
            premises_id=premises_id,
            room_detail=room_detail,
            calibration_interval_days=calibration_interval_days,
            last_calibrated_on=helpers.iso_or_none(last),
            note=note,
            audit_detail=code,
        )
        return monitor_detail(conn, monitor_id)


def record_reading(
    store: Store,
    actor: str,
    monitor_id: int,
    *,
    recorded_by_staff_id: int,
    co2_ppm: int,
    recorded_on: object = None,
    occupancy: int = 0,
    ventilation_action: str = "",
    note: str = "",
) -> Record:
    actor, co2_ppm = helpers.actor_int(actor, co2_ppm, "co2_ppm", 300, 10000)
    occupancy = validation.require_int(occupancy, "occupancy", minimum=0, maximum=10000)
    day = (
        validation.parse_date(recorded_on, "recorded_on")
        if recorded_on is not None
        else date.today()
    )
    validation.require_not_future(day, "recorded_on")
    ventilation_action = validation.optional_text(
        ventilation_action, "ventilation_action", max_len=500
    )
    band = band_for(co2_ppm)
    if band in ("poor", "very_poor") and not ventilation_action:
        raise ValidationError(f"{band} air requires a ventilation action")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, recorded_by_staff_id)
        monitor = helpers.get_row(conn, "air_monitors", monitor_id)
        if monitor["status"] != "in_use":
            raise StateError(f"air monitor {monitor_id} is {monitor['status']}; cannot read")
        reading_id = helpers.insert_audited(
            conn,
            actor,
            "air_readings",
            "air_reading.record",
            monitor_id=monitor_id,
            recorded_by_staff_id=recorded_by_staff_id,
            recorded_on=day,
            co2_ppm=co2_ppm,
            occupancy=occupancy,
            ventilation_action=ventilation_action,
            note=note,
            audit_detail=band or "unassessed",
        )
        detail = monitor_detail(conn, monitor_id)
        detail["reading_id"] = reading_id
        detail["band"] = band
        return detail


def calibrate(
    store: Store, actor: str, monitor_id: int, *, calibrated_on: object = None, note: str = ""
) -> Record:
    actor, day, note = helpers.actor_day_note(actor, calibrated_on, "calibrated_on", note)
    validation.require_not_future(day, "calibrated_on")
    with store.write() as conn:
        monitor = helpers.get_row(conn, "air_monitors", monitor_id)
        if monitor["status"] == "retired":
            raise StateError(f"air monitor {monitor_id} is retired; cannot calibrate")
        history.remember(conn, "air_monitors", monitor, day)
        helpers.update_fields(
            conn, "air_monitors", monitor_id, last_calibrated_on=day, status="in_use", note=note
        )
        return audited(
            conn, actor, "air_monitor.calibrate", "air_monitors", monitor_id, monitor_detail
        )


retire_monitor = listing.retire_maker(
    "air_monitors",
    monitor_detail,
    "air monitor {} already retired",
    "air_monitor.retire",
    name="retire_monitor",
    id_name="monitor_id",
)


list_monitors = listing.detail_lister(
    "air_monitors|code|status:str? as_of:object", monitor_detail, ("choice:status;day", STATUSES)
)


def list_readings(store: Store, *, monitor_id: int) -> list[Record]:
    helpers.get_row(store.conn, "air_monitors", monitor_id)
    rows = store.conn.execute(
        "SELECT id, monitor_id, recorded_by_staff_id, recorded_on, co2_ppm,"
        " occupancy, created_at, updated_at FROM air_readings"
        " WHERE monitor_id = ? ORDER BY recorded_on, id",
        (monitor_id,),
    ).fetchall()
    out = []
    for r in rows:
        entry = helpers.row_dict(r)
        entry["band"] = band_for(int(entry["co2_ppm"]))
        out.append(entry)
    return out


def _air_report_body(store: Store, day: date) -> Record:
    entries = [
        helpers.project(
            m,
            "monitor_id=id code status latest_co2_ppm latest_band latest_reading_on "
            "calibration_due_on calibration_overdue readings",
        )
        for m in list_monitors(store, as_of=day)
    ]
    return {
        "as_of": day.isoformat(),
        **national.notice("report-air"),
        "monitors": entries,
        "poor_air": helpers.select(entries, "status=in_use latest_band=poor|very_poor"),
        "calibration_overdue": helpers.select(entries, "calibration_overdue"),
        "never_read": helpers.select(entries, "status=in_use readings=0"),
    }


air_report = listing.report_maker(_air_report_body)
