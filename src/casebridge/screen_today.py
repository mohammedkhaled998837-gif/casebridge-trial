"""Clinic screen topic: today page.

The screen opens on today: scheduled appointments, deadlines due
today or overdue, and attention counts, all from the same service
code the commands use. Every row carries its undo/fix form (cancel
appointment, edit/cancel deadline) through the existing routes.
"""

import html
import sqlite3
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any

from . import attention, settings
from .errors import CasebridgeError
from .screen_common import _cancel_confirm_label, _clinic_timezone
from .validation import parse_date


def _today(screen: Any) -> date:
    # Choices not entered yet (or unreadable): local date, no guess.
    # A chosen zone the installed tzdata cannot resolve (Windows
    # without the tzdata package) must not crash the today page or
    # move its deadlines: fall back to the device date the same way.
    try:
        zone = settings.clinic_zone(_clinic_timezone(screen))
    except CasebridgeError:
        zone = None
    if zone is not None:
        return datetime.now(zone).date()
    return date.today()


def _zone(screen: Any) -> tzinfo:
    # timezone.utc, not ZoneInfo("UTC"): the fallback must work even
    # where no IANA database is installed (Windows without tzdata).
    try:
        return settings.clinic_zone(_clinic_timezone(screen)) or timezone.utc
    except CasebridgeError:
        return timezone.utc


def _local_start(raw: str, zone: tzinfo) -> datetime:
    parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(zone)


def _rows(
    screen: Any, day: date
) -> tuple[list[Any], list[Any], list[Any], tuple[int, int, int]] | None:
    """Display rows capped at 100; counts are the true totals.

    Appointment day/time are the clinic timezone's, converted from
    the stored offset-aware instant before comparing or showing.
    """
    iso = day.isoformat()
    zone = _zone(screen)
    try:
        candidates = screen.store.conn.execute(
            "SELECT a.id, a.starts_at, a.ends_at, a.purpose, p.full_name,"
            " s.name FROM appointments a"
            " JOIN persons p ON p.id = a.person_id"
            " JOIN staff s ON s.id = a.staff_id"
            " WHERE a.status = 'scheduled'"
            " AND substr(a.starts_at, 1, 10) BETWEEN ? AND ?"
            " ORDER BY a.starts_at, a.id",
            ((day - timedelta(days=2)).isoformat(), (day + timedelta(days=2)).isoformat()),
        ).fetchall()
        due = screen.store.conn.execute(
            "SELECT d.id, d.title, d.due_on, m.title FROM deadlines d"
            " JOIN matters m ON m.id = d.matter_id"
            " WHERE d.status = 'pending' AND d.due_on = ?"
            " ORDER BY d.id LIMIT 100",
            (iso,),
        ).fetchall()
        overdue = screen.store.conn.execute(
            "SELECT d.id, d.title, d.due_on, m.title FROM deadlines d"
            " JOIN matters m ON m.id = d.matter_id"
            " WHERE d.status = 'pending' AND d.due_on < ?"
            " ORDER BY d.due_on, d.id LIMIT 100",
            (iso,),
        ).fetchall()
        due_count = screen.store.conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE status = 'pending' AND due_on = ?", (iso,)
        ).fetchone()[0]
        overdue_count = screen.store.conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE status = 'pending' AND due_on < ?", (iso,)
        ).fetchone()[0]
    except sqlite3.Error:
        # A database failure is not an empty day: say so, never zeros.
        return None
    todays = []
    for row in candidates:
        local = _local_start(row[1], zone)
        if local.date() == day:
            todays.append((row[0], local.isoformat(), row[2], row[3], row[4], row[5]))
    counts = (len(todays), int(due_count), int(overdue_count))
    return todays[:100], due, overdue, counts


def _attention_counts(screen: Any, day: date) -> str:
    try:
        report = attention.attention_report(
            screen.store, as_of=day.isoformat(), choices=screen.choices()
        )
    except (CasebridgeError, sqlite3.Error):  # choices not entered yet
        return "attention=?"
    counts = report["counts"]
    nonzero = {k: v for k, v in counts.items() if v}
    return f"attention={nonzero}"


def page_today(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    day = _today(screen)
    rows = _rows(screen, day)
    if rows is None:
        return f"""<h2 id="today">Today {day.isoformat()}</h2>
<p role="alert">This day is unavailable right now — please retry.</p>
<form method="post" action="/today"><input type="hidden" name="token" value="{token}">
<label>Another day <input name="today" placeholder="2026-01-06" required></label>
<button>Show this day</button></form>
"""
    appointments, due, overdue, counts = rows
    esc = html.escape
    appt_rows = (
        "".join(
            f"<li>{esc(str(r[1])[11:16])} {esc(str(r[3]))} — {esc(str(r[4]))}"
            f" with {esc(str(r[5]))}"
            f'<form method="post" action="/cancel-appointment">'
            f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="appointment_id" value="{r[0]}">'
            + _cancel_confirm_label(
                f"Confirm cancelling the appointment for {r[4]} at {str(r[1])[11:16]}"
            )
            + f"<button>Cancel appointment {r[0]}</button></form></li>"
            for r in appointments
        )
        or "<li>No appointments today</li>"
    )

    def deadline_rows(rows: list[Any]) -> str:
        return "".join(
            f"<li>{esc(str(r[2]))} {esc(str(r[1]))} — {esc(str(r[3]))}"
            f'<form method="post" action="/edit-deadline">'
            f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="deadline_id" value="{r[0]}">'
            f'<label>New date <input name="due_on" value="{esc(str(r[2]), quote=True)}"'
            f" required></label>"
            f"<button>Edit deadline {r[0]}</button></form>"
            f'<form method="post" action="/cancel-deadline">'
            f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="deadline_id" value="{r[0]}">'
            f'<label>Cancel date <input name="on" required></label>'
            f'<label>Reason <input name="reason" required></label>'
            + _cancel_confirm_label(f"Confirm cancelling {r[1]} due {r[2]}")
            + f"<button>Cancel deadline {r[0]}</button></form></li>"
            for r in rows
        )

    shown = "".join(
        f"<p>Showing {len(rows)} of {total}</p>"
        for rows, total in zip((appointments, due, overdue), counts, strict=True)
        if total > len(rows)
    )
    return f"""<h2 id="today">Today {day.isoformat()}</h2>
<p>appointments={counts[0]} deadlines_due={counts[1]} overdue={counts[2]}
{_attention_counts(screen, day)}</p>{shown}
<h3>Today's appointments</h3><ul>{appt_rows}</ul>
<h3>Deadlines due today</h3><ul>{deadline_rows(due) or "<li>None</li>"}</ul>
<h3>Overdue</h3><ul>{deadline_rows(overdue) or "<li>Nothing overdue</li>"}</ul>
<form method="post" action="/today"><input type="hidden" name="token" value="{token}">
<label>Another day <input name="today" placeholder="2026-01-06" required></label>
<button>Show this day</button></form>
"""


def handle_today(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path != "/today":
        return None
    day = parse_date(form.get("today", ""), "today")
    rows = _rows(screen, day)
    if rows is None:
        return f"today={day.isoformat()} day unavailable, please retry"
    appointments, due, overdue, counts = rows
    lines = [
        f"today={day.isoformat()} appointments={counts[0]}"
        f" deadlines_due={counts[1]} overdue={counts[2]}"
        f" {_attention_counts(screen, day)}"
    ]
    lines += [f"appointment {r[1]} {r[3]} {r[4]}" for r in appointments]
    lines += [f"deadline due {r[2]} {r[1]}" for r in due]
    lines += [f"deadline overdue {r[2]} {r[1]}" for r in overdue]
    for shown_rows, total in zip((appointments, due, overdue), counts, strict=True):
        if total > len(shown_rows):
            lines.append(f"shown {len(shown_rows)} of {total}")
    if not appointments and not due and not overdue:
        lines.append("nothing scheduled, due or overdue that day")
    return "\n".join(lines)
