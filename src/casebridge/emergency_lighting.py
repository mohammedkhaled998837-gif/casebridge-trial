"""Emergency lights: functional and duration tests.

Operations only. Each light states its rated duration; a duration test
only passes when the light actually ran for at least its rated minutes,
so the outcome is derived from the measured run, never typed in. A
functional test passes when the lamp lit, which the tester records as
a positive run. A failed test takes the light out of service until a
passing test with the fault remedied returns it. The next test due
date is derived from the last test plus the clinic's own stated test
interval; no interval is assumed, so listing and reporting require
the clinic to state it. Location detail never appears in reports.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("bulkhead", "exit_sign", "spotlight", "strip", "other")
STATUSES = validation.SERVICE_STATUSES
TEST_KINDS = ("functional", "duration")


def _light_flags(conn: Conn, light: Record, day: date, light_id: int) -> None:
    # No interval is stated here, so no due date is derived; a live
    # light that was never tested is overdue whatever the interval.
    light["next_test_due_on"] = None
    light["test_overdue"] = light["status"] != "retired" and not light["last_tested_on"]
    light["tests"] = helpers.child_count(conn, "emergency_light_tests|light_id", light_id)


light_detail = listing.detail_maker("emergency_lights", _light_flags, id_name="light_id")


def add_light(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "bulkhead",
    premises_id: int | None = None,
    location_detail: str = "",
    rated_duration_minutes: int = 180,
    last_tested_on: object = None,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    kind, rated_duration_minutes = helpers.choice_int(
        kind, "kind", KINDS, rated_duration_minutes, "rated_duration_minutes", 1, 1440
    )
    location_detail, note = helpers.optional_pair(
        location_detail, "location_detail", note, "note", first_max=300
    )
    tested = (
        validation.require_not_future(
            validation.parse_date(last_tested_on, "last_tested_on"), "last_tested_on"
        ).isoformat()
        if last_tested_on is not None
        else None
    )
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if helpers.row_exists(conn, "emergency_lights", code=code):
            raise RuleError(f"emergency light {code} already exists")
        light_id = helpers.insert_audited(
            conn,
            actor,
            "emergency_lights",
            "emergency_light.add",
            code=code,
            kind=kind,
            premises_id=premises_id,
            location_detail=location_detail,
            rated_duration_minutes=rated_duration_minutes,
            last_tested_on=tested,
            note=note,
            audit_detail=code,
        )
        return light_detail(conn, light_id)


def record_test(
    store: Store,
    actor: str,
    light_id: int,
    *,
    tested_by_staff_id: int,
    test_kind: str = "functional",
    duration_minutes: int = 0,
    tested_on: object = None,
    fault_detail: str = "",
    remedied: bool = False,
    note: str = "",
) -> Record:
    actor, test_kind = helpers.actor_choice(actor, test_kind, "test_kind", TEST_KINDS)
    duration_minutes = validation.require_int(
        duration_minutes, "duration_minutes", minimum=0, maximum=1440
    )
    day = (
        validation.require_not_future(validation.parse_date(tested_on, "tested_on"), "tested_on")
        if tested_on is not None
        else date.today()
    )
    fault_detail, note = helpers.optional_pair(
        fault_detail, "fault_detail", note, "note", first_max=500
    )
    with store.write() as conn:
        light = helpers.get_row(conn, "emergency_lights", light_id)
        if light["status"] == "retired":
            raise StateError(f"emergency light {light_id} is retired")
        helpers.active_staff(conn, tested_by_staff_id)
        if light["last_tested_on"] and day.isoformat() < helpers.row_text(light, "last_tested_on"):
            raise ValidationError("tested_on cannot be before the last recorded test")
        if test_kind == "duration":
            outcome = "pass" if duration_minutes >= int(light["rated_duration_minutes"]) else "fail"
        else:
            outcome = "pass" if duration_minutes > 0 else "fail"
        if outcome == "fail" and not fault_detail:
            raise ValidationError("a failed emergency light test must name the fault")
        if outcome == "pass" and fault_detail and not remedied:
            raise ValidationError("a passing test with a fault must record it remedied")
        test_id = helpers.insert_fields(
            conn,
            "emergency_light_tests",
            light_id=light_id,
            tested_by_staff_id=tested_by_staff_id,
            tested_on=day.isoformat(),
            test_kind=test_kind,
            duration_minutes=duration_minutes,
            outcome=outcome,
            fault_detail=fault_detail,
            remedied=1 if remedied else 0,
            note=note,
        )
        status = "in_service" if outcome == "pass" else "out_of_service"
        helpers.update_fields(
            conn, "emergency_lights", light_id, status=status, last_tested_on=day.isoformat()
        )
        helpers.audit(
            conn, actor, "emergency_light.test", "emergency_light_tests", test_id, outcome
        )
        result = helpers.fetch_dict(conn, "emergency_light_tests", test_id)
        result["light_status"] = status
        return result


retire_light = listing.retire_maker(
    "emergency_lights",
    light_detail,
    "emergency light {} is already retired",
    "emergency_light.retire",
    name="retire_light",
    id_name="light_id",
)


def list_lights(
    store: Store,
    *,
    test_interval_days: int,
    status: str | None = None,
    kind: str | None = None,
    as_of: object = None,
) -> list[Record]:
    test_interval_days = validation.require_int(
        test_interval_days, "test_interval_days", minimum=1, maximum=3650
    )
    if status is not None:
        status = validation.require_choice(status, "status", STATUSES)
    if kind is not None:
        kind = validation.require_choice(kind, "kind", KINDS)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    clauses: list[str] = []
    params: list[object] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(
        f"SELECT id FROM emergency_lights{where} ORDER BY code, id", params
    ).fetchall()
    lights = [light_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    for light in lights:
        helpers.derive_due(
            light, day, f"last_tested_on {test_interval_days} next_test_due_on test_overdue"
        )
    return lights


list_tests = listing.row_lister(
    "emergency_light_tests|tested_on, id|light_id:int!",
    "id, light_id, tested_by_staff_id, tested_on, test_kind, duration_minutes, outcome, remedied",
    "parent_only:emergency_lights:light_id;eq:light_id",
)


def attention_lights(store: Store) -> list[Record]:
    """Lights needing attention without judging a test interval:
    out of service, or live and never tested. Overdue judgement
    needs the clinic's stated interval, so it stays in the report."""
    rows = store.conn.execute(
        "SELECT id, code, status, last_tested_on FROM emergency_lights "
        "WHERE status = 'out_of_service' "
        "OR (status != 'retired' AND last_tested_on IS NULL) ORDER BY code, id"
    ).fetchall()
    return [dict(row) for row in rows]


def emergency_lighting_report(
    store: Store, *, test_interval_days: int, as_of: object = None, due_within_days: int = 7
) -> Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    lights = list_lights(store, test_interval_days=test_interval_days, as_of=day)
    entries = helpers.project_all(
        lights,
        "light_id=id code kind status rated_duration_minutes last_tested_on "
        "next_test_due_on test_overdue",
    )
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    return {
        "as_of": day.isoformat(),
        "lights": entries,
        "overdue": helpers.flagged(entries, "test_overdue"),
        "out_of_service": [e for e in entries if e["status"] == "out_of_service"],
        "due_soon": [
            e
            for e in entries
            if e["status"] != "retired"
            and e["next_test_due_on"] is not None
            and day.isoformat() <= helpers.row_text(e, "next_test_due_on") <= horizon
        ],
        "never_tested": [
            e for e in entries if e["status"] != "retired" and e["last_tested_on"] is None
        ],
        "totals": {
            "lights": len(entries),
            **helpers.field_totals(entries, "status", "in_service out_of_service"),
            "test_overdue": sum(1 for e in entries if e["test_overdue"]),
        },
    }
