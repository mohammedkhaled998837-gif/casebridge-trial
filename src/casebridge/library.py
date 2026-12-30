"""Resource library items and staff loans.

Operations only. An item states its total copies and loan period;
available copies are always derived as copies minus outstanding
loans, never typed in, and the due date is derived from the loan
date. Loaning beyond availability, loaning withdrawn items, and
returning a closed loan are refused. A lost loan shrinks total
copies so availability stays honest. Shelf detail never exports or
appears in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row, audited
from .errors import RuleError, StateError
from .store import Store

KINDS = ("book", "guide", "form_pack", "dvd", "journal", "other")
STATUSES = ("active", "withdrawn")
CONDITIONS = ("good", "damaged")
LOAN_STATUSES = ("outstanding", "returned", "lost")


def _item_flags(conn: entries.Conn, item: entries.Record, day: date, item_id: int) -> None:
    outstanding = helpers.row_count(
        conn, "library_loans WHERE item_id = ? AND status = 'outstanding'", (item_id,)
    )
    overdue = helpers.row_count(
        conn,
        "library_loans WHERE item_id = ? AND status = 'outstanding' AND due_on < ?",
        (item_id, day.isoformat()),
    )
    item["outstanding"] = outstanding
    item["available"] = int(item["copies_total"]) - outstanding
    item["overdue_loans"] = overdue


item_detail = listing.detail_maker("library_items", _item_flags, id_name="item_id")


def add_item(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    kind: str = "book",
    copies_total: int = 1,
    loan_days: int = 14,
    shelf_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    title = validation.require_text(title, "title")
    kind = validation.require_choice(kind, "kind", KINDS)
    copies_total = validation.require_int(copies_total, "copies_total", minimum=1, maximum=100000)
    loan_days = validation.require_int(loan_days, "loan_days", minimum=1, maximum=365)
    shelf_detail = validation.optional_text(shelf_detail, "shelf_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM library_items WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"library item {code} already exists")
        item_id = helpers.insert_audited(
            conn,
            actor,
            "library_items",
            "library.item_add",
            "code title kind copies_total loan_days shelf_detail note",
            (code, title, kind, copies_total, loan_days, shelf_detail, note),
            audit_detail=code,
        )
        return item_detail(conn, item_id)


def add_copies(
    store: Store, actor: str, item_id: int, *, copies: int, note: str = ""
) -> entries.Record:
    actor, copies = helpers.actor_int(actor, copies, "copies", 1, 100000)
    note = validation.optional_text(note, "note", max_len=500)
    with store.write() as conn:
        item = helpers.get_row(conn, "library_items", item_id)
        if item["status"] == "withdrawn":
            raise StateError(f"library item {item_id} is withdrawn")
        conn.execute(
            "UPDATE library_items SET copies_total = copies_total + ?, note = ?,"
            " updated_at = ? WHERE id = ?",
            (copies, note or item["note"], helpers.now_iso(), item_id),
        )
        return audited(
            conn,
            actor,
            "library.add_copies",
            "library_items",
            item_id,
            item_detail,
            f"copies={copies}",
        )


def withdraw_item(store: Store, actor: str, item_id: int, *, note: str) -> entries.Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        item = helpers.get_row(conn, "library_items", item_id)
        if item["status"] == "withdrawn":
            raise StateError(f"library item {item_id} is already withdrawn")
        if item_detail(conn, item_id)["outstanding"]:
            raise RuleError("cannot withdraw a library item with outstanding loans")
        helpers.update_fields(conn, "library_items", item_id, "status note", ("withdrawn", note))
        return audited(conn, actor, "library.withdraw", "library_items", item_id, item_detail)


list_items = listing.detail_lister(
    "library_items|code, id|status:str? kind:str? as_of:object",
    item_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


def loan_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    staff_id: int,
    loaned_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, day, note = helpers.actor_day_note(actor, loaned_on, "loaned_on", note)
    with store.write() as conn:
        item = helpers.get_row(conn, "library_items", item_id)
        if item["status"] == "withdrawn":
            raise StateError(f"library item {item_id} is withdrawn")
        helpers.active_staff(conn, staff_id)
        detail = item_detail(conn, item_id, as_of=day)
        if int(detail["available"]) < 1:
            raise RuleError(f"no copies of {item['code']} available to loan")
        due = day + timedelta(days=int(item["loan_days"]))
        loan_id = helpers.insert_audited(
            conn,
            actor,
            "library_loans",
            "library.loan",
            "item_id staff_id loaned_on due_on note",
            (item_id, staff_id, day.isoformat(), due.isoformat(), note),
        )
        result = helpers.fetch_dict(conn, "library_loans", loan_id)
        result["available_after"] = item_detail(conn, item_id, as_of=day)["available"]
        return result


def return_loan(
    store: Store,
    actor: str,
    loan_id: int,
    *,
    returned_on: object = None,
    condition: str = "good",
    note: str = "",
) -> entries.Record:
    actor, condition, day = helpers.choice_day_inputs(
        actor, condition, CONDITIONS, returned_on, "condition/returned_on"
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        loan = helpers.get_row(conn, "library_loans", loan_id)
        if loan["status"] != "outstanding":
            raise StateError(f"library loan {loan_id} is {loan['status']}")
        helpers.require_order(day, loan["loaned_on"], "returned_on cannot be before loaned_on")
        helpers.update_fields(
            conn,
            "library_loans",
            loan_id,
            "status returned_on condition note",
            ("returned", day.isoformat(), condition, note or loan["note"]),
        )
        helpers.audit(conn, actor, "library.return", "library_loans", loan_id, condition)
        result = helpers.fetch_dict(conn, "library_loans", loan_id)
        result["days_late"] = max(0, entries.days_since(loan, "due_on", day))
        return result


def mark_lost(
    store: Store, actor: str, loan_id: int, *, note: str, lost_on: object = None
) -> entries.Record:
    """Mark an outstanding loan lost, shrinking total copies by one."""
    actor, note = helpers.actor_text(actor, note, "note", 500)
    day = validation.parse_date(lost_on, "lost_on") if lost_on is not None else date.today()
    with store.write() as conn:
        loan = helpers.get_row(conn, "library_loans", loan_id)
        if loan["status"] != "outstanding":
            raise StateError(f"library loan {loan_id} is {loan['status']}")
        helpers.require_order(day, loan["loaned_on"], "lost_on cannot be before loaned_on")
        helpers.update_fields(
            conn, "library_loans", loan_id, "status lost_on note", ("lost", day.isoformat(), note)
        )
        conn.execute(
            "UPDATE library_items SET copies_total = copies_total - 1, updated_at = ? WHERE id = ?",
            (helpers.now_iso(), int(loan["item_id"])),
        )
        return audit_row(conn, actor, "library.lost", "library_loans", loan_id)


def list_loans(
    store: Store,
    *,
    item_id: int | None = None,
    staff_id: int | None = None,
    status: entries.OptText = None,
    as_of: object = None,
) -> list[entries.Record]:
    result = listing.row_list(
        store,
        "library_loans|due_on, id",
        "id, item_id, staff_id, loaned_on, due_on, returned_on, condition, status, lost_on",
        (
            ("choice", "status", status, LOAN_STATUSES),
            ("day", as_of),
            ("parent", "item_id", item_id, "library_items"),
            ("parent", "staff_id", staff_id, "staff"),
        ),
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    for entry in result:
        entry["overdue"] = bool(
            entry["status"] == "outstanding" and str(entry["due_on"]) < day.isoformat()
        )
    return result


def _library_report_body(store: Store, day: date) -> entries.Record:
    items = list_items(store, as_of=day)
    rows = [
        helpers.project(
            i, "item_id=id code title kind status copies_total outstanding available overdue_loans"
        )
        for i in items
    ]
    loans = list_loans(store, as_of=day)
    return {
        "as_of": day.isoformat(),
        "items": rows,
        "overdue_loans": [loan for loan in loans if loan["overdue"]],
        "outstanding_loans": [loan for loan in loans if loan["status"] == "outstanding"],
        "totals": {
            "items": len(rows),
            "active": sum(1 for e in rows if e["status"] == "active"),
            "copies": sum(int(e["copies_total"]) for e in rows if e["status"] == "active"),
            "available_copies": sum(int(e["available"]) for e in rows if e["status"] == "active"),
            "outstanding_loans": sum(1 for loan in loans if loan["status"] == "outstanding"),
            "overdue_loans": sum(1 for loan in loans if loan["overdue"]),
            "lost_loans": sum(1 for loan in loans if loan["status"] == "lost"),
        },
    }


library_report = listing.report_maker(_library_report_body)
