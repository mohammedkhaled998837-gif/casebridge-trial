"""Water outlets: flushing and temperature checks.

Operations only. Each outlet states its flush interval; the next flush
due date is derived from the last recorded flush, never typed in. A
check records how long the outlet was flushed and, optionally, a
temperature in tenths of a degree Celsius. The verdict is derived: hot
outlets must reach at least 50.0C and cold outlets below 20.0C, and a
check that flushed for under the clinic's stated minimum cannot pass. A failed check
takes the outlet out of service until a passing check returns it.
Location detail never appears in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, history, listing, national, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("hot_tap", "cold_tap", "shower", "tank", "other")
STATUSES = validation.SERVICE_STATUSES


def _verdict(
    kind: str, flushed_minutes: int, temperature_tenths: int | None, minimum_flush_minutes: int
) -> str:
    if flushed_minutes < minimum_flush_minutes:
        return "fail"
    if temperature_tenths is None:
        return "pass"
    if kind == "other":
        return "pass"
    country = national.selected()
    if country is None:
        return "unassessed"
    if kind in ("hot_tap", "shower", "tank"):
        return "pass" if temperature_tenths >= country.hot_water_outlet_min_c * 10 else "fail"
    if kind == "cold_tap":
        return "pass" if temperature_tenths < country.cold_water_below_c * 10 else "fail"
    return "pass"


def outlet_detail(
    conn: entries.Conn, outlet_id: int, *, as_of: date | None = None
) -> entries.Record:
    day = as_of or date.today()
    outlet = helpers.row_dict(helpers.get_row(conn, "water_outlets", outlet_id))
    history.restore(conn, "water_outlets", outlet, day)
    helpers.derive_due(
        outlet, day, "last_flushed_on flush_interval_days next_flush_due_on flush_overdue"
    )
    outlet["checks"] = helpers.row_count(
        conn, "water_checks WHERE outlet_id = ? AND checked_on <= ?", (outlet_id, day.isoformat())
    )
    return outlet


def add_outlet(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "cold_tap",
    premises_id: int | None = None,
    location_detail: str = "",
    flush_interval_days: int = 7,
    last_flushed_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).upper()
    kind = validation.require_choice(kind, "kind", KINDS)
    flush_interval_days = validation.require_int(flush_interval_days, "flush_interval_days", 1, 365)
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    flushed = (
        validation.parse_date(last_flushed_on, "last_flushed_on").isoformat()
        if last_flushed_on is not None
        else None
    )
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM water_outlets WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"water outlet {code} already exists")
        outlet_id = helpers.insert_fields(
            conn,
            "water_outlets",
            "code kind premises_id location_detail flush_interval_days last_flushed_on note",
            (code, kind, premises_id, location_detail, flush_interval_days, flushed, note),
        )
        return audited(
            conn, actor, "water.outlet_add", "water_outlets", outlet_id, outlet_detail, code
        )


def record_check(
    store: Store,
    actor: str,
    outlet_id: int,
    *,
    checked_by_staff_id: int,
    flushed_minutes: int,
    minimum_flush_minutes: int,
    temperature_tenths: int | None = None,
    checked_on: object = None,
    action_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    flushed_minutes = validation.require_int(
        flushed_minutes, "flushed_minutes", minimum=0, maximum=1440
    )
    minimum_flush_minutes = validation.require_int(
        minimum_flush_minutes, "minimum_flush_minutes", minimum=1, maximum=1440
    )
    if temperature_tenths is not None:
        temperature_tenths = validation.require_int(
            temperature_tenths, "temperature_tenths", -500, 1500
        )
    day = (
        validation.parse_date(checked_on, "checked_on") if checked_on is not None else date.today()
    )
    action_detail = validation.optional_text(action_detail, "action_detail", max_len=500)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        outlet = helpers.get_row(conn, "water_outlets", outlet_id)
        if outlet["status"] == "retired":
            raise StateError(f"water outlet {outlet_id} is retired")
        helpers.active_staff(conn, checked_by_staff_id)
        if outlet["last_flushed_on"] and day.isoformat() < str(outlet["last_flushed_on"]):
            raise ValidationError("checked_on cannot be before the last recorded flush")
        history.remember(conn, "water_outlets", outlet, day)
        verdict = _verdict(
            str(outlet["kind"]), flushed_minutes, temperature_tenths, minimum_flush_minutes
        )
        if verdict == "fail" and not action_detail:
            raise ValidationError("a failed water check must name the action taken")
        check_id = helpers.insert_fields(
            conn,
            "water_checks",
            "outlet_id checked_by_staff_id checked_on flushed_minutes "
            "temperature_tenths verdict action_detail note",
            (
                outlet_id,
                checked_by_staff_id,
                day.isoformat(),
                flushed_minutes,
                temperature_tenths,
                verdict,
                action_detail,
                note,
            ),
        )
        status = "in_service" if verdict == "pass" else "out_of_service"
        if verdict == "unassessed":
            status = str(outlet["status"])
        flushed_on = day.isoformat() if flushed_minutes > 0 else outlet["last_flushed_on"]
        helpers.update_fields(
            conn, "water_outlets", outlet_id, "status last_flushed_on", (status, flushed_on)
        )
        helpers.audit(conn, actor, "water.check", "water_checks", check_id, verdict)
        result = helpers.row_dict(helpers.get_row(conn, "water_checks", check_id))
        result["outlet_status"] = status
        return result


def retire_outlet(store: Store, actor: str, outlet_id: int, *, note: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        outlet = helpers.get_row(conn, "water_outlets", outlet_id)
        if outlet["status"] == "retired":
            raise StateError(f"water outlet {outlet_id} is already retired")
        helpers.update_fields(conn, "water_outlets", outlet_id, "status note", ("retired", note))
        return audited(conn, actor, "water.retire", "water_outlets", outlet_id, outlet_detail)


list_outlets = listing.detail_lister(
    "water_outlets|code, id|status:str? kind:str? as_of:object",
    outlet_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


list_checks = listing.row_lister(
    "water_checks|checked_on, id|outlet_id:int!",
    "id, outlet_id, checked_by_staff_id, checked_on, flushed_minutes, temperature_tenths, verdict",
    "parent_only:water_outlets:outlet_id;eq:outlet_id",
)


def water_report(store: Store, *, as_of: object = None, due_within_days: int = 2) -> entries.Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    outlets = list_outlets(store, as_of=day)
    rows = [
        helpers.project(
            o, "outlet_id=id code kind status last_flushed_on next_flush_due_on flush_overdue"
        )
        for o in outlets
    ]
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    return {
        "as_of": day.isoformat(),
        **national.notice("report-water"),
        "outlets": rows,
        "overdue": [e for e in rows if e["flush_overdue"]],
        "out_of_service": [e for e in rows if e["status"] == "out_of_service"],
        "due_soon": [
            e
            for e in rows
            if e["status"] != "retired"
            and e["next_flush_due_on"] is not None
            and day.isoformat() <= str(e["next_flush_due_on"]) <= horizon
        ],
        "never_flushed": [
            e for e in rows if e["status"] != "retired" and e["last_flushed_on"] is None
        ],
        "totals": {
            **national.notice("report-water"),
            "outlets": len(rows),
            "in_service": sum(1 for e in rows if e["status"] == "in_service"),
            "out_of_service": sum(1 for e in rows if e["status"] == "out_of_service"),
            "flush_overdue": sum(1 for e in rows if e["flush_overdue"]),
        },
    }
