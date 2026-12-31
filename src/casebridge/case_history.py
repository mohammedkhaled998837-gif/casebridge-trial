"""Case, deadline and referral facts visible at the close of a desk day."""

from datetime import date

from . import helpers, history
from .entries import Conn, Record


def _rows(conn: Conn, table: str, fields: str, day: date, since: str) -> list[Record]:
    rows = [
        dict(row)
        for row in conn.execute(
            f"SELECT {fields} FROM {table} WHERE {since} <= ?", (day.isoformat(),)
        )
    ]
    for row in rows:
        history.restore(conn, table, row, day)
    return rows


def pending(conn: Conn, day: date) -> list[Record]:
    rows = helpers.select_rows(
        conn,
        "deadlines WHERE substr(created_at,1,10) <= ? "
        "AND (status='pending' OR completed_on > ?) ORDER BY due_on,id",
        (day.isoformat(), day.isoformat()),
    )
    for row in rows:
        history.restore(conn, "deadlines", row, day)
    return sorted(rows, key=lambda row: (row["due_on"], row["id"]))


def open_referrals(conn: Conn, day: date) -> list[Record]:
    rows = helpers.select_rows(
        conn, "referrals WHERE sent_on <= ? ORDER BY sent_on, id", (day.isoformat(),)
    )
    for row in rows:
        history.restore(conn, "referrals", row, day)
    return [r for r in rows if r["status"] in ("sent", "accepted")]


def case_rows(conn: Conn, day: date) -> list[Record]:
    matters = _rows(conn, "matters", "id, issue_area, status, closed_on", day, "opened_on")
    for matter in matters:
        if matter["closed_on"] and matter["closed_on"] > day.isoformat():
            matter["status"] = "open"
    return matters


def summary(conn: Conn, day: date) -> Record:
    intakes = _rows(conn, "intakes", "id, issue_area, status, created_at", day, "received_on")
    matters = case_rows(conn, day)
    opened = {r["id"] for r in matters if r["status"] != "closed"}
    deadlines = pending(conn, day)
    appointments = _rows(conn, "appointments", "id, status", day, "substr(created_at,1,10)")
    documents = _rows(
        conn, "documents", "id, matter_id, required, status", day, "substr(created_at,1,10)"
    )
    return helpers.report_dict(
        day,
        intakes_by_status=helpers.group_entries(intakes, "status"),
        intakes_by_issue=helpers.group_entries(intakes, "issue_area"),
        matters_by_status=helpers.group_entries(matters, "status"),
        matters_by_issue=helpers.group_entries(matters, "issue_area"),
        deadlines_pending=len(deadlines),
        deadlines_overdue=sum(r["due_on"] < day.isoformat() for r in deadlines),
        appointments_scheduled=helpers.status_count(appointments, "scheduled"),
        referrals_open=len(open_referrals(conn, day)),
        documents_outstanding=sum(
            r["matter_id"] in opened and r["required"] and r["status"] in ("needed", "received")
            for r in documents
        ),
    )
