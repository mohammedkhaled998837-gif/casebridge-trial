"""Duty rota: periods, shifts, swaps and coverage reporting.

Operations only. A rota period is drafted, published, then closed;
shifts can be added while drafting or published, but a published
shift changes hands only through an approved swap decided by a
supervisor or coordinator who is neither party. Overlap checks stop
a staff member holding two shifts at once, and a minimum rest gap
between shifts on adjacent days is enforced. The rota records cover;
it never calculates pay, overtime or leave.
"""

from datetime import date, timedelta

from . import helpers, history, national, validation
from .entries import Conn, Counts, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

PERIOD_STATUSES = ("draft", "published", "closed", "cancelled")
SHIFT_KINDS = ("duty", "on_call", "clinic", "intake", "admin")
SHIFT_STATUSES = ("assigned", "cancelled", "completed")
SWAP_STATUSES = ("requested", "approved", "rejected", "cancelled")
APPROVER_ROLES = validation.LEAD_ROLES
TRANSITIONS = {
    "draft": ("published", "cancelled"),
    "published": ("closed", "cancelled"),
    "closed": (),
    "cancelled": (),
}


def _staff_name(conn: Conn, staff_id: int) -> str:
    return str(helpers.get_row(conn, "staff", staff_id)["name"])


def period_detail(conn: Conn, period_id: int, *, as_of: date | None = None) -> Record:
    period = helpers.row_dict(helpers.get_row(conn, "rota_periods", period_id))
    shifts = helpers.select_rows(
        conn, "rota_shifts WHERE period_id = ? ORDER BY shift_date, start_minute, id", (period_id,)
    )
    if as_of:
        history.restore(conn, "rota_periods", period, as_of)
    for shift in shifts:
        if as_of:
            history.restore(conn, "rota_shifts", shift, as_of)
        shift.update(
            staff_name=_staff_name(conn, int(shift["staff_id"])),
            duration_minutes=int(shift["end_minute"]) - int(shift["start_minute"]),
        )
    period["shifts"] = shifts
    live = [s for s in shifts if s["status"] != "cancelled"]
    period.update(
        shift_count=len(live), total_minutes=sum(int(s["duration_minutes"]) for s in live)
    )
    starts = date.fromisoformat(str(period["starts_on"]))
    ends = date.fromisoformat(str(period["ends_on"]))
    period["days"] = (ends - starts).days + 1
    by_day: Counts = {}
    for shift in live:
        by_day[str(shift["shift_date"])] = by_day.get(str(shift["shift_date"]), 0) + 1
    required = int(period["required_per_day"])
    gaps = []
    day = starts
    while day <= ends:
        covered = by_day.get(day.isoformat(), 0)
        if covered < required:
            gaps.append(
                {
                    "date": day.isoformat(),
                    "covered": covered,
                    "required": required,
                    "shortfall": required - covered,
                }
            )
        day += timedelta(days=1)
    period.update(coverage_gaps=gaps, gap_days=len(gaps))
    return period


def add_period(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    starts_on: object,
    ends_on: object,
    max_period_days: int,
    team: str = "clinic",
    required_per_day: int = 1,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    title = validation.require_text(title, "title")
    team = validation.require_text(team, "team", max_len=60)
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends < starts:
        raise ValidationError("ends_on must not be before starts_on")
    max_period_days = validation.require_int(max_period_days, "max_period_days", 1, 3660)
    if (ends - starts).days + 1 > max_period_days:
        raise ValidationError(
            f"rota period exceeds the clinic limit max_period_days={max_period_days}"
        )
    required_per_day = validation.require_int(
        required_per_day, "required_per_day", minimum=1, maximum=50
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM rota_periods WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"rota period code {code} already exists")
        overlap = conn.execute(
            "SELECT id, code FROM rota_periods WHERE team = ?"
            " AND status IN ('draft', 'published')"
            " AND starts_on <= ? AND ends_on >= ?",
            (team, ends.isoformat(), starts.isoformat()),
        ).fetchone()
        if overlap is not None:
            raise RuleError(
                f"team {team} already has rota period {overlap['code']} covering these dates"
            )
        period_id = helpers.insert_fields(
            conn,
            "rota_periods",
            "code title team starts_on ends_on required_per_day note",
            (code, title, team, starts.isoformat(), ends.isoformat(), required_per_day, note),
        )
        helpers.audit(conn, actor, "rota.period_add", "rota_periods", period_id, code)
        return period_detail(conn, period_id)


def transition_period(
    store: Store, actor: str, period_id: int, *, to_status: str, on: object = None, note: str = ""
) -> Record:
    actor, to_status, day, note = helpers.transition_inputs(
        actor, to_status, PERIOD_STATUSES, on, note, "status/on/note"
    )
    if to_status in ("published", "closed"):
        # Publishing or closing already happened; cancelling a plan
        # ahead stays a legitimate plan change.
        validation.require_not_future(day, "on")
    with store.write() as conn:
        period = helpers.get_row(conn, "rota_periods", period_id)
        current = str(period["status"])
        if to_status not in TRANSITIONS[current]:
            raise StateError(f"rota period {period_id} is {current}; cannot become {to_status}")
        history.remember(conn, "rota_periods", period, day)
        if to_status != "published":
            for shift in conn.execute(
                "SELECT * FROM rota_shifts WHERE period_id=? AND status='assigned'", (period_id,)
            ).fetchall():
                _remember_shift(conn, shift, day)
        if to_status == "published":
            live = helpers.row_count(
                conn, "rota_shifts WHERE period_id = ? AND status != 'cancelled'", (period_id,)
            )
            if not live:
                raise RuleError("cannot publish a rota period with no shifts")
            detail = period_detail(conn, period_id)
            if detail["gap_days"]:
                raise RuleError(f"cannot publish: {detail['gap_days']} day(s) below required cover")
            helpers.update_fields(
                conn,
                "rota_periods",
                period_id,
                "status published_on",
                ("published", day.isoformat()),
            )
        elif to_status == "closed":
            pending = helpers.row_count(
                conn,
                "rota_swaps sw JOIN rota_shifts s ON s.id = sw.shift_id"
                " WHERE s.period_id = ? AND sw.status = 'requested'",
                (period_id,),
            )
            if pending:
                raise RuleError(f"cannot close with {pending} undecided swap request(s)")
            helpers.update_fields(
                conn, "rota_periods", period_id, "status closed_on", ("closed", day.isoformat())
            )
            conn.execute(
                "UPDATE rota_shifts SET status = 'completed', updated_at = ?"
                " WHERE period_id = ? AND status = 'assigned' AND shift_date <= ?",
                (helpers.now_iso(), period_id, str(period["ends_on"])),
            )
        else:  # cancelled
            if not note:
                raise ValidationError("cancelling a rota period requires a note")
            helpers.update_fields(
                conn, "rota_periods", period_id, "status note", ("cancelled", note)
            )
            conn.execute(
                "UPDATE rota_shifts SET status = 'cancelled', updated_at = ?"
                " WHERE period_id = ? AND status = 'assigned'",
                (helpers.now_iso(), period_id),
            )
            conn.execute(
                "UPDATE rota_swaps SET status = 'cancelled', updated_at = ?"
                " WHERE status = 'requested' AND shift_id IN"
                " (SELECT id FROM rota_shifts WHERE period_id = ?)",
                (helpers.now_iso(), period_id),
            )
        helpers.audit(conn, actor, "rota.period_transition", "rota_periods", period_id, to_status)
        return period_detail(conn, period_id)


def _check_clash(
    conn: Conn,
    staff_id: int,
    day: date,
    start: int,
    end: int,
    *,
    exclude_shift_id: int | None = None,
) -> None:
    rows = conn.execute(
        "SELECT * FROM rota_shifts WHERE staff_id = ? AND status = 'assigned'"
        " AND shift_date BETWEEN ? AND ?",
        (staff_id, (day - timedelta(days=1)).isoformat(), (day + timedelta(days=1)).isoformat()),
    ).fetchall()
    new_start = day.toordinal() * 1440 + start
    new_end = day.toordinal() * 1440 + end
    for row in rows:
        if exclude_shift_id is not None and int(row["id"]) == exclude_shift_id:
            continue
        other_day = date.fromisoformat(str(row["shift_date"]))
        other_start = other_day.toordinal() * 1440 + int(row["start_minute"])
        other_end = other_day.toordinal() * 1440 + int(row["end_minute"])
        if new_start < other_end and other_start < new_end:
            raise RuleError(
                f"staff {staff_id} already has a shift overlapping {day} "
                f"{start}-{end} (shift {row['id']})"
            )
        gap = max(new_start - other_end, other_start - new_end)
        country = national.selected()
        if country is not None and gap < country.daily_rest_minutes:
            raise RuleError(
                f"staff {staff_id} would have under {country.daily_rest_minutes // 60} hours rest"
                f" around shift {row['id']}"
            )


def add_shift(
    store: Store,
    actor: str,
    *,
    period_id: int,
    staff_id: int,
    shift_date: object,
    start_minute: int,
    end_minute: int,
    max_shift_minutes: int,
    kind: str = "duty",
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    day = validation.parse_date(shift_date, "shift_date")
    start_minute = validation.require_int(start_minute, "start_minute", minimum=0, maximum=1439)
    end_minute = validation.require_int(end_minute, "end_minute", minimum=1, maximum=1440)
    if end_minute <= start_minute:
        raise ValidationError("end_minute must be after start_minute")
    max_shift_minutes = validation.require_int(max_shift_minutes, "max_shift_minutes", 1, 1440)
    if end_minute - start_minute > max_shift_minutes:
        raise ValidationError(
            f"shift exceeds the clinic limit max_shift_minutes={max_shift_minutes}"
        )
    kind, note = helpers.choice_note(kind, "kind", SHIFT_KINDS, note)
    with store.write() as conn:
        period = helpers.get_row(conn, "rota_periods", period_id)
        if period["status"] not in ("draft", "published"):
            raise StateError(f"rota period {period_id} is {period['status']}; shifts are frozen")
        if not str(period["starts_on"]) <= day.isoformat() <= str(period["ends_on"]):
            raise ValidationError("shift_date falls outside the rota period")
        helpers.active_staff(conn, staff_id)
        _check_clash(conn, staff_id, day, start_minute, end_minute)
        shift_id = helpers.insert_fields(
            conn,
            "rota_shifts",
            "period_id staff_id shift_date start_minute end_minute kind note",
            (period_id, staff_id, day.isoformat(), start_minute, end_minute, kind, note),
        )
        helpers.audit(conn, actor, "rota.shift_add", "rota_shifts", shift_id, day.isoformat())
        return shift_detail(conn, shift_id)


def _remember_shift(conn: Conn, shift: helpers.Row, day: date) -> None:
    history.remember(conn, "rota_shifts", shift, day)
    for swap in conn.execute(
        "SELECT * FROM rota_swaps WHERE shift_id=? AND status='requested'", (shift["id"],)
    ).fetchall():
        history.remember(conn, "rota_swaps", swap, day)


def shift_detail(conn: Conn, shift_id: int, *, as_of: date | None = None) -> Record:
    shift = helpers.row_dict(helpers.get_row(conn, "rota_shifts", shift_id))
    if as_of:
        history.restore(conn, "rota_shifts", shift, as_of)
    shift.update(
        staff_name=_staff_name(conn, int(shift["staff_id"])),
        duration_minutes=int(shift["end_minute"]) - int(shift["start_minute"]),
    )
    period = helpers.fetch_dict(conn, "rota_periods", int(shift["period_id"]))
    if as_of:
        history.restore(conn, "rota_periods", period, as_of)
    shift.update(period_code=str(period["code"]), period_status=str(period["status"]))
    return shift


def cancel_shift(store: Store, actor: str, shift_id: int, *, reason: str = "") -> Record:
    actor = helpers.require_actor(actor)
    reason = validation.optional_text(reason, "reason")
    with store.write() as conn:
        shift = helpers.get_row(conn, "rota_shifts", shift_id)
        if shift["status"] != "assigned":
            raise StateError(f"shift {shift_id} is {shift['status']}; cannot cancel")
        period = helpers.get_row(conn, "rota_periods", int(shift["period_id"]))
        if period["status"] == "published" and not reason:
            raise ValidationError("cancelling a published shift requires a reason")
        if period["status"] not in ("draft", "published"):
            raise StateError(f"rota period is {period['status']}; shifts are frozen")
        _remember_shift(conn, shift, validation.today())
        helpers.update_fields(
            conn,
            "rota_shifts",
            shift_id,
            "status note",
            ("cancelled", reason or str(shift["note"])),
        )
        conn.execute(
            "UPDATE rota_swaps SET status = 'cancelled', updated_at = ?"
            " WHERE shift_id = ? AND status = 'requested'",
            (helpers.now_iso(), shift_id),
        )
        helpers.audit(conn, actor, "rota.shift_cancel", "rota_shifts", shift_id, reason)
        return shift_detail(conn, shift_id)


from .rota_swaps import (  # noqa: E402
    cancel_swap as cancel_swap,
    clone_period as clone_period,
    decide_swap as decide_swap,
    list_periods as list_periods,
    list_shifts as list_shifts,
    request_swap as request_swap,
    rota_report as rota_report,
    swap_detail as swap_detail,
)
