"""Pest control contracts: visits derive due dates and activity state.

Operations only. Each contract states its visit interval; the next
visit due date is derived from the last recorded visit, never typed.
A visit finding high activity puts the contract into treatment until
a later visit finds none or low activity. Contractor and treatment
detail never appear in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

PESTS = ("rodents", "insects", "birds", "wasps", "other")
ACTIVITIES = ("none", "low", "high")
STATUSES = ("active", "treatment", "suspended", "ended")


def _contract_flags(
    conn: entries.Conn, contract: entries.Record, day: date, contract_id: int
) -> None:
    helpers.derive_due(
        contract,
        day,
        "last_visit_on visit_interval_days next_visit_due_on visit_overdue",
        active=("active", "treatment"),
    )
    contract["visits"] = helpers.row_count(
        conn, "pest_visits WHERE contract_id = ?", (contract_id,)
    )


contract_detail = listing.detail_maker("pest_contracts", _contract_flags, id_name="contract_id")


def add_contract(
    store: Store,
    actor: str,
    *,
    code: str,
    pest: str = "rodents",
    premises_id: int | None = None,
    contractor_detail: str = "",
    visit_interval_days: int = 42,
    last_visit_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    pest = validation.require_choice(pest, "pest", PESTS)
    visit_interval_days = validation.require_int(visit_interval_days, "visit_interval_days", 7, 365)
    last = (
        validation.require_not_future(
            validation.parse_date(last_visit_on, "last_visit_on"), "last_visit_on"
        )
        if last_visit_on is not None
        else None
    )
    contractor_detail = validation.optional_text(
        contractor_detail, "contractor_detail", max_len=300
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM pest_contracts WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"pest contract {code} already exists")
        contract_id = helpers.insert_fields(
            conn,
            "pest_contracts",
            code=code,
            pest=pest,
            premises_id=premises_id,
            contractor_detail=contractor_detail,
            visit_interval_days=visit_interval_days,
            last_visit_on=entries.iso_or_none(last),
            note=note,
        )
        helpers.audit(conn, actor, "pest_contract.add", "pest_contracts", contract_id, code)
        return contract_detail(conn, contract_id)


def record_visit(
    store: Store,
    actor: str,
    contract_id: int,
    *,
    visited_by_staff_id: int,
    activity_found: str,
    visited_on: object = None,
    treatment_detail: str = "",
    recommendations_done: bool = True,
    note: str = "",
) -> entries.Record:
    actor, activity_found, day = helpers.choice_day_inputs(
        actor, activity_found, ACTIVITIES, visited_on, "activity_found/visited_on"
    )
    validation.require_not_future(day, "visited_on")
    treatment_detail = validation.optional_text(treatment_detail, "treatment_detail", max_len=500)
    if activity_found == "high" and not treatment_detail:
        raise ValidationError("high activity requires a treatment record")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, visited_by_staff_id)
        contract = helpers.get_row(conn, "pest_contracts", contract_id)
        if contract["status"] == "ended":
            raise StateError(f"pest contract {contract_id} has ended; cannot visit")
        if contract["last_visit_on"] and day.isoformat() < str(contract["last_visit_on"]):
            raise ValidationError("visited_on cannot be before the last visit")
        visit_id = helpers.insert_fields(
            conn,
            "pest_visits",
            contract_id=contract_id,
            visited_by_staff_id=visited_by_staff_id,
            visited_on=day.isoformat(),
            activity_found=activity_found,
            treatment_detail=treatment_detail,
            recommendations_done=int(recommendations_done),
            note=note,
        )
        status = "treatment" if activity_found == "high" else "active"
        helpers.update_fields(
            conn,
            "pest_contracts",
            contract_id,
            status=status,
            activity=activity_found,
            last_visit_on=day.isoformat(),
        )
        helpers.audit(conn, actor, "pest_visit.record", "pest_visits", visit_id, activity_found)
        return contract_detail(conn, contract_id)


def end_contract(store: Store, actor: str, contract_id: int, *, note: str) -> entries.Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        contract = helpers.get_row(conn, "pest_contracts", contract_id)
        if contract["status"] == "ended":
            raise StateError(f"pest contract {contract_id} already ended")
        if contract["activity"] == "high":
            raise StateError("cannot end a contract with high activity unresolved")
        helpers.update_fields(conn, "pest_contracts", contract_id, status="ended", note=note)
        helpers.audit(conn, actor, "pest_contract.end", "pest_contracts", contract_id, "")
        return contract_detail(conn, contract_id)


list_contracts = listing.detail_lister(
    "pest_contracts|code|status:str? pest:str? as_of:object",
    contract_detail,
    ("choice:status;choice:pest;day", STATUSES, PESTS),
)


list_visits = listing.row_lister(
    "pest_visits|visited_on, id|contract_id:int!",
    "id, contract_id, visited_by_staff_id, visited_on, "
    "activity_found, recommendations_done, created_at, updated_at",
    "parent_only:pest_contracts:contract_id;eq:contract_id",
)


def pest_report(store: Store, *, as_of: object = None, due_within_days: int = 14) -> entries.Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.as_of_day(as_of)
    rows = [
        helpers.project(
            c,
            "contract_id=id code pest status activity last_visit_on next_visit_due_on "
            "visit_overdue visits",
        )
        for c in list_contracts(store, as_of=day)
    ]
    horizon = day + timedelta(days=due_within_days)
    return {
        "as_of": day.isoformat(),
        "contracts": rows,
        "in_treatment": [e for e in rows if e["status"] == "treatment"],
        "visit_overdue": [e for e in rows if e["visit_overdue"]],
        "due_within": [
            e
            for e in rows
            if e["next_visit_due_on"]
            and day.isoformat() <= str(e["next_visit_due_on"]) <= horizon.isoformat()
            and e["status"] in ("active", "treatment")
        ],
        "never_visited": [e for e in rows if e["last_visit_on"] is None and e["status"] != "ended"],
    }
