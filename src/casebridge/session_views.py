"""Read views for clinic sessions: detail, listing and reports."""

from . import entries, helpers, listing, validation
from .session_rules import covered_languages
from .store import Store


def session_detail(conn: entries.Conn, session_id: int) -> entries.Record:
    session = helpers.row_dict(helpers.get_row(conn, "clinic_sessions", session_id))
    session["staff"] = helpers.query_dicts(
        conn,
        "SELECT ss.staff_id, ss.role, s.name, s.languages FROM session_staff ss"
        " JOIN staff s ON s.id = ss.staff_id WHERE ss.session_id = ? ORDER BY ss.id",
        (session_id,),
    )
    session["interpreters"] = helpers.query_dicts(
        conn,
        "SELECT si.interpreter_id, si.language, i.name FROM session_interpreters si"
        " JOIN interpreters i ON i.id = si.interpreter_id"
        " WHERE si.session_id = ? ORDER BY si.id",
        (session_id,),
    )
    covered = covered_languages(conn, session_id)
    bookings = helpers.query_dicts(
        conn,
        "SELECT b.*, p.full_name AS person_name, p.language AS person_language"
        " FROM session_bookings b JOIN persons p ON p.id = b.person_id"
        " WHERE b.session_id = ? ORDER BY b.id",
        (session_id,),
    )
    for booking in bookings:
        booking["interpreter_needed"] = booking["person_language"] not in covered
    session["bookings"] = bookings
    session["booked_count"] = entries.count(bookings, "status=booked")
    session["waitlisted_count"] = entries.count(bookings, "status=waitlisted")
    session["seats_free"] = max(0, session["capacity"] - session["booked_count"])
    session["languages_needed"] = sorted(
        {
            b["person_language"]
            for b in bookings
            if b["status"] in ("booked", "waitlisted") and b["interpreter_needed"]
        }
    )
    return session


list_sessions = listing.detail_lister(
    "clinic_sessions|starts_at, id|status:str? issue_area:str?",
    session_detail,
    (
        ("choice", "status", "status", ("scheduled", "completed", "cancelled")),
        ("choice", "issue_area", "issue_area", validation.ISSUE_AREAS),
    ),
)


def get_session(store: Store, session_id: int) -> entries.Record:
    return session_detail(store.conn, session_id)


def session_report(store: Store) -> list[entries.Record]:
    rows = helpers.query_dicts(
        store.conn,
        "SELECT s.id, s.title, s.issue_area, s.status, s.capacity, s.starts_at,"
        " SUM(CASE WHEN b.status = 'booked' THEN 1 ELSE 0 END) AS booked,"
        " SUM(CASE WHEN b.status = 'waitlisted' THEN 1 ELSE 0 END) AS waitlisted,"
        " SUM(CASE WHEN b.status = 'attended' THEN 1 ELSE 0 END) AS attended,"
        " SUM(CASE WHEN b.status = 'no_show' THEN 1 ELSE 0 END) AS no_shows"
        " FROM clinic_sessions s LEFT JOIN session_bookings b ON b.session_id = s.id"
        " GROUP BY s.id ORDER BY s.starts_at, s.id",
    )
    result = []
    for row in rows:
        entry = dict(row)
        for key in ("booked", "waitlisted", "attended", "no_shows"):
            entry[key] = int(entry[key] or 0)
        entry["utilisation_percent"] = round(
            100 * (entry["booked"] + entry["attended"]) / entry["capacity"], 1
        )
        result.append(entry)
    return result


def interpreter_needs(store: Store) -> list[entries.Record]:
    """Upcoming sessions with booked languages still uncovered."""
    result = []
    for session in list_sessions(store, status="scheduled"):
        if session["languages_needed"]:
            result.append(
                {
                    "session_id": session["id"],
                    "title": session["title"],
                    "starts_at": session["starts_at"],
                    "languages_needed": session["languages_needed"],
                    "bookings_needing_interpreter": sum(
                        1
                        for b in session["bookings"]
                        if b["status"] in ("booked", "waitlisted") and b["interpreter_needed"]
                    ),
                }
            )
    return result
