"""Overlap and language-coverage rules for clinic sessions.

Kept apart from the session service so the scheduling invariants
(staff, interpreters and booked clients are never double-booked)
can be read and tested on their own.
"""

from datetime import datetime

from .entries import Conn, Row
from .errors import ConflictError


def _overlaps(starts: datetime, ends: datetime, other_start: str, other_end: str) -> bool:
    return starts < datetime.fromisoformat(other_end) and datetime.fromisoformat(other_start) < ends


def check_person_free(conn: Conn, person_id: int, starts: datetime, ends: datetime) -> None:
    for row in conn.execute(
        "SELECT id, starts_at, ends_at FROM appointments"
        " WHERE person_id = ? AND status = 'scheduled'",
        (person_id,),
    ):
        if _overlaps(starts, ends, row["starts_at"], row["ends_at"]):
            raise ConflictError(f"client already has appointment {row['id']} overlapping session")
    for row in conn.execute(
        "SELECT b.id, s.starts_at, s.ends_at FROM session_bookings b"
        " JOIN clinic_sessions s ON s.id = b.session_id"
        " WHERE b.person_id = ? AND b.status = 'booked' AND s.status = 'scheduled'",
        (person_id,),
    ):
        if _overlaps(starts, ends, row["starts_at"], row["ends_at"]):
            raise ConflictError(f"client already booked into session booking {row['id']}")


# Assignee roles whose double-booking rules share one shape: the
# appointments column, the session link table and its alias. Internal
# identifiers only; never user input.
_ASSIGNEES = {
    "staff": ("staff_id", "session_staff", "ss"),
    "interpreter": ("interpreter_id", "session_interpreters", "si"),
}


def _check_assignee_free(
    conn: Conn,
    role: str,
    assignee_id: int,
    starts: datetime,
    ends: datetime,
    exclude_session: int | None,
) -> None:
    column, link_table, alias = _ASSIGNEES[role]
    for row in conn.execute(
        "SELECT id, starts_at, ends_at FROM appointments"
        f" WHERE {column} = ? AND status = 'scheduled'",
        (assignee_id,),
    ):
        if _overlaps(starts, ends, row["starts_at"], row["ends_at"]):
            raise ConflictError(f"{role} {assignee_id} has appointment {row['id']} overlapping")
    for row in conn.execute(
        "SELECT s.id, s.starts_at, s.ends_at"
        f" FROM {link_table} {alias} JOIN clinic_sessions s ON s.id = {alias}.session_id"
        f" WHERE {alias}.{column} = ? AND s.status = 'scheduled'",
        (assignee_id,),
    ):
        if row["id"] != exclude_session and _overlaps(
            starts, ends, row["starts_at"], row["ends_at"]
        ):
            raise ConflictError(f"{role} {assignee_id} already assigned to session {row['id']}")


def check_staff_free(
    conn: Conn,
    staff_id: int,
    starts: datetime,
    ends: datetime,
    *,
    exclude_session: int | None = None,
) -> None:
    _check_assignee_free(conn, "staff", staff_id, starts, ends, exclude_session)


def check_interpreter_free(
    conn: Conn,
    interpreter_id: int,
    starts: datetime,
    ends: datetime,
    *,
    exclude_session: int | None = None,
) -> None:
    _check_assignee_free(conn, "interpreter", interpreter_id, starts, ends, exclude_session)


def session_times(session: Row) -> tuple[datetime, datetime]:
    return datetime.fromisoformat(session["starts_at"]), datetime.fromisoformat(session["ends_at"])


def covered_languages(conn: Conn, session_id: int) -> set[str]:
    covered: set[str] = set()
    for row in conn.execute(
        "SELECT s.languages FROM session_staff ss JOIN staff s ON s.id = ss.staff_id"
        " WHERE ss.session_id = ?",
        (session_id,),
    ):
        covered.update(row["languages"].split(","))
    for row in conn.execute(
        "SELECT language FROM session_interpreters WHERE session_id = ?", (session_id,)
    ):
        covered.add(row["language"])
    return covered
