"""Physical site keys, fobs and access cards.

Operations only. Each key is tracked by a label the clinic chooses
("front door", "records cabinet") and its issue history: who holds
it, since when, and when it is due back. Key codes, alarm
combinations and safe combinations are never stored — a register
that recorded them would itself become the security risk. A lost
key stays on the register as lost until it is found or retired, so
the gap is visible rather than silently forgotten.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, OptText, Record, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store

KEY_KINDS = ("key", "fob", "card")
KEY_STATUSES = ("available", "issued", "lost", "retired")
ISSUE_STATUSES = ("issued", "returned", "lost")
RETURN_CONDITIONS = ("good", "damaged")


def key_detail(conn: Conn, key_id: int, *, as_of: date | None = None) -> Record:
    day = as_of or date.today()
    key = helpers.row_dict(helpers.get_row(conn, "site_keys", key_id))
    if key["premises_id"] is not None:
        key["premises_name"] = str(
            helpers.get_row(conn, "premises", int(key["premises_id"]))["name"]
        )
    else:
        key["premises_name"] = None
    issues = helpers.select_rows(
        conn, "key_issues WHERE key_id = ? ORDER BY issued_on DESC, id DESC", (key_id,)
    )
    for issue in issues:
        issue["staff_name"] = str(helpers.get_row(conn, "staff", int(issue["staff_id"]))["name"])
        issue["overdue"] = bool(
            issue["status"] == "issued"
            and issue["due_back_on"]
            and str(issue["due_back_on"]) < day.isoformat()
        )
        issue["days_held"] = (
            (day - date.fromisoformat(str(issue["issued_on"]))).days
            if issue["status"] == "issued"
            else None
        )
    key["issues"] = issues
    current = next((i for i in issues if i["status"] == "issued"), None)
    key["current_issue"] = current
    key["holder_name"] = current["staff_name"] if current else None
    key["overdue"] = bool(current and current["overdue"])
    return key


def add_key(
    store: Store,
    actor: str,
    *,
    code: str,
    label: str,
    kind: str = "key",
    premises_id: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    label = validation.require_text(label, "label")
    kind = validation.require_choice(kind, "kind", KEY_KINDS)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM site_keys WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"site key {code} already exists")
        key_id = helpers.insert_fields(
            conn, "site_keys", code=code, label=label, kind=kind, premises_id=premises_id, note=note
        )
        return audited(conn, actor, "keys.key_add", "site_keys", key_id, key_detail, code)


def issue_key(
    store: Store,
    actor: str,
    *,
    key_id: int,
    staff_id: int,
    issued_on: object = None,
    due_back_on: object = None,
    note: str = "",
) -> Record:
    actor, issued = helpers.actor_day(actor, issued_on, "issued_on")
    validation.require_not_future(issued, "issued_on")
    due = validation.parse_date(due_back_on, "due_back_on") if due_back_on is not None else None
    if due is not None and due < issued:
        raise ValidationError("due_back_on must not precede issued_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        key = helpers.get_row(conn, "site_keys", key_id)
        if key["status"] != "available":
            raise StateError(f"key {key['code']} is {key['status']}; only available keys issue")
        helpers.active_staff(conn, staff_id)
        issue_id = helpers.insert_fields(
            conn,
            "key_issues",
            key_id=key_id,
            staff_id=staff_id,
            issued_on=issued.isoformat(),
            due_back_on=due.isoformat() if due else None,
            note=note,
        )
        helpers.update_fields(conn, "site_keys", key_id, status="issued")
        helpers.audit(conn, actor, "keys.issue", "key_issues", issue_id, str(key["code"]))
        return key_detail(conn, key_id, as_of=issued)


def return_key(
    store: Store,
    actor: str,
    *,
    key_id: int,
    returned_on: object = None,
    condition: str = "good",
    note: str = "",
) -> Record:
    actor, returned = helpers.actor_day(actor, returned_on, "returned_on")
    validation.require_not_future(returned, "returned_on")
    condition = validation.require_choice(condition, "condition", RETURN_CONDITIONS)
    note = validation.optional_text(note, "note")
    if condition == "damaged" and not note:
        raise ValidationError("a damaged return requires a note")
    with store.write() as conn:
        key = helpers.get_row(conn, "site_keys", key_id)
        issue = conn.execute(
            "SELECT * FROM key_issues WHERE key_id = ? AND status = 'issued'"
            " ORDER BY id DESC LIMIT 1",
            (key_id,),
        ).fetchone()
        if issue is None:
            raise StateError(f"key {key['code']} is not currently issued")
        if returned < date.fromisoformat(str(issue["issued_on"])):
            raise ValidationError("returned_on must not precede issued_on")
        helpers.update_fields(
            conn,
            "key_issues",
            int(issue["id"]),
            status="returned",
            returned_on=returned.isoformat(),
            return_condition=condition,
            note=note or str(issue["note"]),
        )
        helpers.update_fields(conn, "site_keys", key_id, status="available")
        helpers.audit(conn, actor, "keys.return", "key_issues", int(issue["id"]), condition)
        return key_detail(conn, key_id, as_of=returned)


def report_lost(store: Store, actor: str, *, key_id: int, on: object = None, note: str) -> Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    note = validation.require_text(note, "note")
    with store.write() as conn:
        key = helpers.get_row(conn, "site_keys", key_id)
        if key["status"] in ("lost", "retired"):
            raise StateError(f"key {key['code']} is already {key['status']}")
        issue = conn.execute(
            "SELECT * FROM key_issues WHERE key_id = ? AND status = 'issued'"
            " ORDER BY id DESC LIMIT 1",
            (key_id,),
        ).fetchone()
        if issue is not None:
            helpers.update_fields(conn, "key_issues", int(issue["id"]), status="lost", note=note)
        helpers.update_fields(conn, "site_keys", key_id, status="lost", note=note)
        helpers.audit(conn, actor, "keys.lost", "site_keys", key_id, str(key["code"]))
        return key_detail(conn, key_id, as_of=day)


def found_key(store: Store, actor: str, *, key_id: int, note: str = "") -> Record:
    actor = helpers.require_actor(actor)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        key = helpers.get_row(conn, "site_keys", key_id)
        if key["status"] != "lost":
            raise StateError(f"key {key['code']} is {key['status']}; only lost keys are found")
        helpers.update_fields(
            conn, "site_keys", key_id, status="available", note=note or str(key["note"])
        )
        return audited(conn, actor, "keys.found", "site_keys", key_id, key_detail, str(key["code"]))


def retire_key(store: Store, actor: str, *, key_id: int, note: str) -> Record:
    actor, note = helpers.actor_text(actor, note, "note")
    with store.write() as conn:
        key = helpers.get_row(conn, "site_keys", key_id)
        if key["status"] == "issued":
            raise RuleError(f"key {key['code']} is issued; get it back before retiring")
        if key["status"] == "retired":
            raise StateError(f"key {key['code']} is already retired")
        helpers.update_fields(conn, "site_keys", key_id, status="retired", note=note)
        return audited(
            conn, actor, "keys.retire", "site_keys", key_id, key_detail, str(key["code"])
        )


def list_keys(
    store: Store,
    *,
    status: OptText = None,
    premises_id: int | None = None,
    staff_id: int | None = None,
    as_of: object = None,
) -> list[Record]:
    keys = listing.detail_list(
        store,
        "site_keys|code",
        key_detail,
        (
            ("choice", "status", status, KEY_STATUSES),
            ("day", as_of),
            ("parent", "premises_id", premises_id, "premises"),
        ),
    )
    if staff_id is not None:
        helpers.check_ref(store.conn, "staff", staff_id)
        keys = [
            k
            for k in keys
            if k["current_issue"] and int(k["current_issue"]["staff_id"]) == staff_id
        ]
    return keys


def _keys_report_body(store: Store, day: date) -> Record:
    keys = list_keys(store, as_of=day)
    overdue = [k for k in keys if k["overdue"]]
    lost = [k for k in keys if k["status"] == "lost"]
    holders: dict[int, Record] = {}
    for key in keys:
        issue = key["current_issue"]
        if issue:
            holder = holders.setdefault(
                int(issue["staff_id"]),
                {
                    "staff_id": int(issue["staff_id"]),
                    "staff_name": issue["staff_name"],
                    "keys_held": 0,
                    "overdue": 0,
                },
            )
            holder["keys_held"] += 1
            holder["overdue"] += 1 if issue["overdue"] else 0
    # Inactive staff still holding keys is a leaver-process gap.
    inactive_holders = helpers.rows_dict(
        store.conn.execute(
            "SELECT s.id AS staff_id, s.name AS staff_name, COUNT(*) AS keys_held"
            " FROM key_issues i JOIN staff s ON s.id = i.staff_id"
            " WHERE i.status = 'issued' AND s.active = 0 GROUP BY s.id ORDER BY s.id"
        ).fetchall()
    )
    return {
        "as_of": day.isoformat(),
        "keys": [{k: v for k, v in key.items() if k != "issues"} for key in keys],
        "overdue": [{k: v for k, v in key.items() if k != "issues"} for key in overdue],
        "lost": [{k: v for k, v in key.items() if k != "issues"} for key in lost],
        "holders": sorted(holders.values(), key=lambda h: -int(h["keys_held"])),
        "inactive_holders": inactive_holders,
        "totals": {
            "keys": len(keys),
            "available": sum(1 for k in keys if k["status"] == "available"),
            "issued": sum(1 for k in keys if k["status"] == "issued"),
            "lost": len(lost),
            "retired": sum(1 for k in keys if k["status"] == "retired"),
            "overdue": len(overdue),
            "inactive_holders": len(inactive_holders),
        },
    }


keys_report = listing.report_maker(_keys_report_body)


def key_audit(store: Store, *, counted_codes: StrList) -> Record:
    """Reconcile a physical key count against the register.

    ``counted_codes`` are the codes of keys physically in the key
    cabinet. Available keys missing from the count, counted codes the
    register does not know, and counted keys the register believes
    are issued or lost are all discrepancies to investigate.
    """
    counted = {validation.require_text(code, "code", max_len=40).upper() for code in counted_codes}
    keys = list_keys(store)
    by_code = {str(k["code"]): k for k in keys}
    missing = [
        {"code": k["code"], "label": k["label"]}
        for k in keys
        if k["status"] == "available" and str(k["code"]) not in counted
    ]
    unexpected = sorted(code for code in counted if code not in by_code)
    status_mismatch = [
        {
            "code": code,
            "register_status": by_code[code]["status"],
            "holder_name": by_code[code]["holder_name"],
        }
        for code in sorted(counted & set(by_code))
        if by_code[code]["status"] != "available"
    ]
    return {
        "counted": len(counted),
        "missing_from_cabinet": missing,
        "unknown_codes": unexpected,
        "status_mismatch": status_mismatch,
        "clean": not missing and not unexpected and not status_mismatch,
        "totals": {
            "missing": len(missing),
            "unknown": len(unexpected),
            "mismatch": len(status_mismatch),
        },
    }
