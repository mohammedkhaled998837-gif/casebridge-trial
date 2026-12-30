"""Portable-appliance (PAT) testing register.

Operations only. An appliance states its test interval; the next
due date is always derived from the last test, never typed in. A
failed test takes the appliance out of service and must name the
fault; only a later pass returns it. Retired appliances cannot be
tested. Location detail and fault text never export or appear in
reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("kettle", "heater", "computer", "printer", "extension_lead", "charger", "other")
STATUSES = validation.SERVICE_STATUSES
OUTCOMES = validation.PASS_FAIL


def _appliance_flags(
    conn: entries.Conn, item: entries.Record, day: date, appliance_id: int
) -> None:
    helpers.derive_due(item, day, "last_tested_on test_interval_days next_due_on overdue")
    item["ready"] = bool(item["status"] == "in_service" and not item["overdue"])


appliance_detail = listing.detail_maker("pat_appliances", _appliance_flags, id_name="appliance_id")


def add_appliance(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "other",
    premises_id: int | None = None,
    location_detail: str = "",
    test_interval_days: int = 365,
    last_tested_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    kind, test_interval_days = helpers.choice_int(
        kind, "kind", KINDS, test_interval_days, "test_interval_days", 1, 3650
    )
    last = (
        validation.require_not_future(
            validation.parse_date(last_tested_on, "last_tested_on"), "last_tested_on"
        )
        if last_tested_on is not None
        else None
    )
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if helpers.first_row(conn, "SELECT id FROM pat_appliances WHERE code = ?", (code,)):
            raise RuleError(f"PAT appliance {code} already exists")
        appliance_id = helpers.insert_fields(
            conn,
            "pat_appliances",
            "code kind premises_id location_detail test_interval_days last_tested_on note",
            (
                code,
                kind,
                premises_id,
                location_detail,
                test_interval_days,
                entries.iso_or_none(last),
                note,
            ),
        )
        return audited(
            conn, actor, "pat.appliance_add", "pat_appliances", appliance_id, appliance_detail, code
        )


def record_test(
    store: Store,
    actor: str,
    appliance_id: int,
    *,
    tested_by_staff_id: int,
    outcome: str,
    tested_on: object = None,
    fault_detail: str = "",
    remedied: bool = False,
    note: str = "",
) -> entries.Record:
    actor, outcome, day = helpers.choice_day_inputs(
        actor, outcome, OUTCOMES, tested_on, "outcome/tested_on"
    )
    validation.require_not_future(day, "tested_on")
    fault_detail = validation.optional_text(fault_detail, "fault_detail", max_len=500)
    note = validation.optional_text(note, "note")
    if outcome == "fail" and not fault_detail:
        raise ValidationError("a failed PAT test must name the fault_detail")
    if outcome == "pass" and fault_detail and not remedied:
        raise ValidationError("a pass with fault_detail must record remedied")
    with store.write() as conn:
        item = helpers.get_row(conn, "pat_appliances", appliance_id)
        if item["status"] == "retired":
            raise StateError(f"PAT appliance {appliance_id} is retired")
        helpers.active_staff(conn, tested_by_staff_id)
        if item["last_tested_on"] and day.isoformat() < str(item["last_tested_on"]):
            raise ValidationError("tested_on cannot be before the last recorded test")
        test_id = helpers.insert_fields(
            conn,
            "pat_tests",
            "appliance_id tested_by_staff_id tested_on outcome fault_detail remedied note",
            (
                appliance_id,
                tested_by_staff_id,
                day.isoformat(),
                outcome,
                fault_detail,
                1 if remedied else 0,
                note,
            ),
        )
        status = "in_service" if outcome == "pass" else "out_of_service"
        helpers.update_fields(
            conn, "pat_appliances", appliance_id, "status last_tested_on", (status, day.isoformat())
        )
        helpers.audit(conn, actor, "pat.test", "pat_tests", test_id, outcome)
        result = helpers.row_dict(helpers.get_row(conn, "pat_tests", test_id))
        result["appliance_status"] = status
        return result


retire_appliance = listing.retire_maker(
    "pat_appliances",
    appliance_detail,
    "PAT appliance {} is already retired",
    "pat.retire",
    name="retire_appliance",
    id_name="appliance_id",
)


list_appliances = listing.detail_lister(
    "pat_appliances|code, id|status:str? kind:str? as_of:object",
    appliance_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


list_tests = listing.row_lister(
    "pat_tests|tested_on, id|appliance_id:int!",
    "id, appliance_id, tested_by_staff_id, tested_on, outcome, remedied",
    "parent_only:pat_appliances:appliance_id;eq:appliance_id",
)


def pat_report(store: Store, *, as_of: object = None, due_within_days: int = 30) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=1095
    )
    items = list_appliances(store, as_of=day)
    rows = helpers.project_all(
        items,
        "appliance_id=id code kind premises_id status test_interval_days last_tested_on "
        "next_due_on overdue ready",
    )
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    due_soon = [
        e
        for e in rows
        if e["status"] != "retired"
        and e["next_due_on"]
        and day.isoformat() <= str(e["next_due_on"]) <= horizon
    ]
    return {
        "as_of": day.isoformat(),
        "appliances": rows,
        "overdue": [e for e in rows if e["overdue"]],
        "out_of_service": helpers.matching(rows, "status", "out_of_service"),
        "due_soon": due_soon,
        "totals": {
            "appliances": len(rows),
            **helpers.flag_totals(rows, "ready overdue"),
            "out_of_service": sum(1 for e in rows if e["status"] == "out_of_service"),
            "never_tested": sum(
                1 for e in rows if e["status"] != "retired" and not e["last_tested_on"]
            ),
        },
    }
