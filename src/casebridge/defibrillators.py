"""Defibrillators (AEDs): readiness from expiry dates and checks.

Operations only. Readiness is derived, never typed: a unit is ready
only while its pads and battery are in date and its latest check
passed with pads present and the cabinet accessible. Expired
consumables or a failed check mark it not ready until remedied and
rechecked. Each unit states its own check interval at registration
(the clinic's choice, never assumed); the next check due date
derives from the last check plus that interval. Location and
findings detail never appear in reports.
"""

from datetime import date

from . import helpers, validation
from .audit_tail import audited
from .entries import Conn, Counts, OptRecord, Record, Row, iso_or_none
from .equipment_engine import LifecycleHooks, bind
from .equipment_specs_lifts_boilers import SPECS
from .errors import StateError, ValidationError
from .store import Store

SELF_TESTS = validation.PASS_FAIL
STATUSES = SPECS[3].statuses


def _expired(value: object, day: date) -> bool:
    return value is None or date.fromisoformat(str(value)) < day


def _derived_early_day(item: Record, day: date) -> None:
    item["pads_expired"] = _expired(item["pads_expire_on"], day)
    item["battery_expired"] = _expired(item["battery_expire_on"], day)


def _derived_pre_due(item: Record, latest: OptRecord, day: date) -> None:
    item["latest_self_test"] = latest["self_test"] if latest else None
    item["latest_check_ok"] = bool(
        latest
        and latest["self_test"] == "pass"
        and latest["pads_present"]
        and latest["cabinet_accessible"]
    )


def _derived_mid(item: Record) -> None:
    item["ready"] = bool(
        item["status"] != "retired"
        and not item["pads_expired"]
        and not item["battery_expired"]
        and item["latest_check_ok"]
    )


def _post_insert(
    conn: Conn, item_id: int, row: Row, values: Counts, flags: dict[str, bool], outcome: str
) -> str:
    detail = defibrillator_detail(conn, item_id)
    return "ready" if detail["ready"] else "not_ready"


def _expiring(entries: list[Record], day: date, horizon: date) -> list[Record]:
    return [
        entry
        for entry in entries
        if entry["status"] != "retired"
        and any(
            entry[field] and day.isoformat() <= str(entry[field]) <= horizon.isoformat()
            for field in ("pads_expire_on", "battery_expire_on")
        )
    ]


(
    defibrillator_detail,
    add_defibrillator,
    record_check,
    retire_defibrillator,
    list_defibrillators,
    list_checks,
    defibrillator_report,
) = bind(
    SPECS[3],
    LifecycleHooks(
        detail_required=lambda values, flags, outcome: (
            outcome == "fail" or not flags["pads_present"] or not flags["cabinet_accessible"]
        ),
        detail_required_message="a problem check requires a findings record",
        derived_early_day=_derived_early_day,
        derived_pre_due=_derived_pre_due,
        derived_mid=_derived_mid,
        post_insert=_post_insert,
        unsound_predicate=lambda entry: not entry["ready"] and entry["status"] != "retired",
        due_bucket=("expiring_within", _expiring),
        entry_keys=tuple(
            "defibrillator_id code status ready check_interval_days pads_expire_on "
            "battery_expire_on "
            "pads_expired battery_expired last_check_on next_check_due_on check_overdue "
            "latest_self_test checks".split()
        ),
    ),
)


def _refresh_status(conn: Conn, unit_id: int) -> None:
    detail = defibrillator_detail(conn, unit_id)
    if detail["status"] == "retired":
        return
    status = "ready" if detail["ready"] else "not_ready"
    helpers.update_fields(conn, "defibrillators", unit_id, status=status)


def replace_consumables(
    store: Store,
    actor: str,
    defibrillator_id: int,
    *,
    pads_expire_on: object = None,
    battery_expire_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    if pads_expire_on is None and battery_expire_on is None:
        raise ValidationError("state the new pads and/or battery expiry")
    pads = validation.optional_date(pads_expire_on, "pads_expire_on")
    battery = validation.optional_date(battery_expire_on, "battery_expire_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        unit = helpers.get_row(conn, "defibrillators", defibrillator_id)
        if unit["status"] == "retired":
            raise StateError(f"defibrillator {defibrillator_id} is retired")
        conn.execute(
            "UPDATE defibrillators SET pads_expire_on = COALESCE(?, pads_expire_on),"
            " battery_expire_on = COALESCE(?, battery_expire_on), note = ?,"
            " updated_at = ? WHERE id = ?",
            (iso_or_none(pads), iso_or_none(battery), note, helpers.now_iso(), defibrillator_id),
        )
        _refresh_status(conn, defibrillator_id)
        return audited(
            conn,
            actor,
            "defibrillator.consumables",
            "defibrillators",
            defibrillator_id,
            defibrillator_detail,
        )
