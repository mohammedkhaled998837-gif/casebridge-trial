"""Utility meters, readings and bills for clinic premises.

Operations only. A meter states its tariff and standing charge up
front; readings are recorded against it and never run backwards
except across a stated dial rollover, so usage between two actual
readings is derived, never typed in. A bill states its period,
billed units and cost; the expected cost is derived from the
tariff and the period length and the variance is shown, labelled
as derived, so an estimated or wrong bill is visible. Bills for
one meter cannot overlap. Meter serials never export or report.
"""

from datetime import date

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

UTILITIES = ("electricity", "gas", "water")
UNITS = ("kwh", "m3", "litres")
METER_STATUSES = validation.ACTIVE_RETIRED
READING_SOURCES = ("actual", "estimated")
BILL_STATUSES = ("unpaid", "paid", "disputed")


def _usage_between(earlier: int, later: int, dial_digits: int) -> int | None:
    if later >= earlier:
        return later - earlier
    if dial_digits:
        return int(10**dial_digits - earlier + later)
    return None


def meter_detail(conn: entries.Conn, meter_id: int, *, as_of: date | None = None) -> entries.Record:
    meter = helpers.row_dict(helpers.get_row(conn, "utility_meters", meter_id))
    day = as_of or date.today()
    history.restore(conn, "utility_meters", meter, day)
    readings = conn.execute(
        "SELECT * FROM meter_readings WHERE meter_id = ? AND read_on <= ? ORDER BY read_on, id",
        (meter_id, day.isoformat()),
    ).fetchall()
    actual = helpers.matching(readings, "source", "actual")
    meter["readings"] = len(readings)
    meter["latest_reading"] = int(readings[-1]["reading_value"]) if readings else None
    meter["latest_reading_on"] = readings[-1]["read_on"] if readings else None
    if len(actual) >= 2:
        meter["usage_between_actuals"] = _usage_between(
            int(actual[-2]["reading_value"]),
            int(actual[-1]["reading_value"]),
            int(meter["dial_digits"]),
        )
        meter["usage_from_on"] = actual[-2]["read_on"]
        meter["usage_to_on"] = actual[-1]["read_on"]
    else:
        meter["usage_between_actuals"] = None
        meter["usage_from_on"] = None
        meter["usage_to_on"] = None
    return meter


def add_meter(
    store: Store,
    actor: str,
    *,
    code: str,
    utility: str = "electricity",
    unit: str = "kwh",
    premises_id: int | None = None,
    supplier_id: int | None = None,
    meter_serial: str = "",
    dial_digits: int = 0,
    tariff_cents_per_unit: int = 0,
    standing_charge_cents_per_day: int = 0,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).upper()
    utility = validation.require_choice(utility, "utility", UTILITIES)
    unit = validation.require_choice(unit, "unit", UNITS)
    meter_serial = validation.optional_text(meter_serial, "meter_serial", max_len=100)
    dial_digits = validation.require_int(dial_digits, "dial_digits", minimum=0, maximum=12)
    tariff_cents_per_unit = validation.require_int(
        tariff_cents_per_unit, "tariff_cents_per_unit", 0, 1_000_000
    )
    standing_charge_cents_per_day = validation.require_int(
        standing_charge_cents_per_day, "standing_charge_cents_per_day", minimum=0, maximum=1_000_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        helpers.check_ref(conn, "suppliers", supplier_id)
        if helpers.first_row(conn, "SELECT id FROM utility_meters WHERE code = ?", (code,)):
            raise RuleError(f"utility meter {code} already exists")
        meter_id = helpers.insert_fields(
            conn,
            "utility_meters",
            "code premises_id supplier_id utility meter_serial unit "
            "dial_digits tariff_cents_per_unit "
            "standing_charge_cents_per_day note",
            (
                code,
                premises_id,
                supplier_id,
                utility,
                meter_serial,
                unit,
                dial_digits,
                tariff_cents_per_unit,
                standing_charge_cents_per_day,
                note,
            ),
        )
        helpers.audit(conn, actor, "utilities.meter_add", "utility_meters", meter_id, code)
        return meter_detail(conn, meter_id)


def retire_meter(store: Store, actor: str, meter_id: int, *, note: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        meter = helpers.get_row(conn, "utility_meters", meter_id)
        if meter["status"] == "retired":
            raise StateError(f"utility meter {meter_id} is already retired")
        history.remember(conn, "utility_meters", meter)
        helpers.update_fields(conn, "utility_meters", meter_id, "status note", ("retired", note))
        helpers.audit(conn, actor, "utilities.meter_retire", "utility_meters", meter_id, "")
        return meter_detail(conn, meter_id)


def record_reading(
    store: Store,
    actor: str,
    meter_id: int,
    *,
    recorded_by_staff_id: int,
    reading_value: int,
    read_on: object = None,
    source: str = "actual",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reading_value = validation.require_int(
        reading_value, "reading_value", minimum=0, maximum=10**12
    )
    source = validation.require_choice(source, "source", READING_SOURCES)
    day = validation.require_not_future(
        validation.parse_date(read_on, "read_on") if read_on is not None else date.today(),
        "read_on",
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        meter = helpers.get_row(conn, "utility_meters", meter_id)
        if meter["status"] == "retired":
            raise StateError(f"utility meter {meter_id} is retired")
        helpers.active_staff(conn, recorded_by_staff_id)
        digits = int(meter["dial_digits"])
        if digits and reading_value >= 10**digits:
            raise ValidationError("reading_value does not fit the meter dial")
        previous = helpers.first_row(
            conn,
            "SELECT * FROM meter_readings WHERE meter_id = ? AND read_on < ?"
            " ORDER BY read_on DESC, id DESC LIMIT 1",
            (meter_id, day.isoformat()),
        )
        if (
            previous is not None
            and _usage_between(int(previous["reading_value"]), reading_value, digits) is None
        ):
            raise ValidationError("reading_value runs backwards from the previous reading")
        following = helpers.first_row(
            conn,
            "SELECT * FROM meter_readings WHERE meter_id = ? AND read_on > ?"
            " ORDER BY read_on, id LIMIT 1",
            (meter_id, day.isoformat()),
        )
        if (
            following is not None
            and _usage_between(reading_value, int(following["reading_value"]), digits) is None
        ):
            raise ValidationError("reading_value runs past the following reading")
        if helpers.first_row(
            conn,
            "SELECT id FROM meter_readings WHERE meter_id = ? AND read_on = ?",
            (meter_id, day.isoformat()),
        ):
            raise RuleError("a reading already exists for this meter on that date")
        reading_id = helpers.insert_fields(
            conn,
            "meter_readings",
            "meter_id recorded_by_staff_id read_on reading_value source note",
            (meter_id, recorded_by_staff_id, day.isoformat(), reading_value, source, note),
        )
        helpers.audit(conn, actor, "utilities.reading", "meter_readings", reading_id, "")
        reading = helpers.row_dict(helpers.get_row(conn, "meter_readings", reading_id))
        reading["usage_since_previous"] = (
            _usage_between(int(previous["reading_value"]), reading_value, digits)
            if previous is not None
            else None
        )
        return reading


def bill_detail(conn: entries.Conn, bill_id: int, *, as_of: date | None = None) -> entries.Record:
    day = as_of or date.today()
    bill = helpers.row_dict(helpers.get_row(conn, "utility_bills", bill_id))
    history.restore(conn, "utility_bills", bill, day)
    if bill["paid_on"] and bill["paid_on"] > day.isoformat():
        bill.update(status="unpaid", paid_on=None)
    meter = helpers.get_row(conn, "utility_meters", int(bill["meter_id"]))
    start = validation.parse_date(bill["period_start"], "period_start")
    end = validation.parse_date(bill["period_end"], "period_end")
    period_days = (end - start).days + 1
    expected = int(bill["billed_units"]) * int(meter["tariff_cents_per_unit"]) + (
        period_days * int(meter["standing_charge_cents_per_day"])
    )
    bill["period_days"] = period_days
    bill["expected_cost_cents"] = expected
    bill["variance_cents"] = int(bill["billed_cost_cents"]) - expected
    bill["overdue"] = bool(
        bill["status"] == "unpaid" and bill["due_on"] and str(bill["due_on"]) < day.isoformat()
    )
    return bill


def add_bill(
    store: Store,
    actor: str,
    meter_id: int,
    *,
    period_start: object,
    period_end: object,
    billed_units: int = 0,
    billed_cost_cents: int = 0,
    estimated: bool = False,
    due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    start = validation.parse_date(period_start, "period_start")
    end = validation.require_not_future(
        validation.parse_date(period_end, "period_end"), "period_end"
    )
    if end < start:
        raise ValidationError("period_end cannot be before period_start")
    billed_units = validation.require_int(billed_units, "billed_units", minimum=0, maximum=10**9)
    billed_cost_cents = validation.require_int(
        billed_cost_cents, "billed_cost_cents", 0, 100_000_000
    )
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.get_row(conn, "utility_meters", meter_id)
        overlap = helpers.first_row(
            conn,
            "SELECT id FROM utility_bills WHERE meter_id = ?"
            " AND period_start <= ? AND period_end >= ?",
            (meter_id, end.isoformat(), start.isoformat()),
        )
        if overlap:
            raise RuleError("a bill already covers part of this period for this meter")
        bill_id = helpers.insert_fields(
            conn,
            "utility_bills",
            "meter_id period_start period_end billed_units billed_cost_cents estimated due_on note",
            (
                meter_id,
                start.isoformat(),
                end.isoformat(),
                billed_units,
                billed_cost_cents,
                1 if estimated else 0,
                entries.iso_or_none(due),
                note,
            ),
        )
        helpers.audit(conn, actor, "utilities.bill_add", "utility_bills", bill_id, "")
        return bill_detail(conn, bill_id)


def record_bill_outcome(
    store: Store, actor: str, bill_id: int, *, outcome: str, on: object = None, note: str = ""
) -> entries.Record:
    """Mark a bill paid or disputed; a dispute needs a note."""
    actor = helpers.require_actor(actor)
    outcome = validation.require_choice(outcome, "outcome", ("paid", "disputed"))
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    note = validation.optional_text(note, "note", max_len=500)
    if outcome == "disputed" and not note:
        raise ValidationError("a disputed bill needs a note")
    with store.write() as conn:
        bill = helpers.get_row(conn, "utility_bills", bill_id)
        if bill["status"] == "paid":
            raise StateError(f"utility bill {bill_id} is already paid")
        history.remember(conn, "utility_bills", bill, day)
        helpers.update_fields(
            conn,
            "utility_bills",
            bill_id,
            "status paid_on note",
            (
                outcome,
                day.isoformat() if outcome == "paid" else None,
                helpers.or_stored(note, bill, "note"),
            ),
        )
        helpers.audit(conn, actor, f"utilities.bill_{outcome}", "utility_bills", bill_id, "")
        return bill_detail(conn, bill_id, as_of=day)


list_meters = listing.detail_lister(
    "utility_meters|code, id|status:str? utility:str?",
    meter_detail,
    ("choice:status;choice:utility", METER_STATUSES, UTILITIES),
)


list_readings = listing.row_lister(
    "meter_readings|read_on, id|meter_id:int!",
    "id, meter_id, recorded_by_staff_id, read_on, reading_value, source",
    "parent_only:utility_meters:meter_id;eq:meter_id",
)


list_bills = listing.detail_lister(
    "utility_bills|period_start, id|status:str? meter_id:int? as_of:object",
    bill_detail,
    ("choice:status;day;eq:meter_id", BILL_STATUSES),
)


def _utilities_report_body(store: Store, day: date) -> entries.Record:
    meters = [
        meter_detail(store.conn, r[0], as_of=day)
        for r in store.conn.execute("SELECT id FROM utility_meters ORDER BY code, id")
    ]
    bills = list_bills(store, as_of=day)
    # Report entries omit meter serials and notes.
    meter_entries = helpers.project_all(
        meters,
        "meter_id=id code utility unit premises_id status latest_reading "
        "latest_reading_on usage_between_actuals usage_from_on usage_to_on",
    )
    bill_entries = [
        {
            "bill_id": b["id"],
            "meter_id": b["meter_id"],
            "period_start": b["period_start"],
            "period_end": b["period_end"],
            "period_days": b["period_days"],
            "billed_units": b["billed_units"],
            "billed_cost_cents": b["billed_cost_cents"],
            "expected_cost_cents": b["expected_cost_cents"],
            "variance_cents": b["variance_cents"],
            "estimated": bool(b["estimated"]),
            "due_on": b["due_on"],
            "status": b["status"],
            "overdue": b["overdue"],
        }
        for b in bills
    ]
    return {
        "as_of": day.isoformat(),
        "meters": meter_entries,
        "bills": bill_entries,
        "overdue_bills": [b for b in bill_entries if b["overdue"]],
        "estimated_bills": [b for b in bill_entries if b["estimated"]],
        "totals": {
            "meters": len(meter_entries),
            "active_meters": sum(1 for m in meter_entries if m["status"] == "active"),
            "bills": len(bill_entries),
            "unpaid_bills": sum(1 for b in bill_entries if b["status"] == "unpaid"),
            "overdue_bills": sum(1 for b in bill_entries if b["overdue"]),
            "disputed_bills": sum(1 for b in bill_entries if b["status"] == "disputed"),
            "billed_cost_cents": sum(int(b["billed_cost_cents"]) for b in bill_entries),
            "variance_cents": sum(int(b["variance_cents"]) for b in bill_entries),
        },
    }


utilities_report = listing.report_maker(_utilities_report_body)
