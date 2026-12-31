"""Duty rota shift swaps, listings, coverage report and period cloning."""

from datetime import date
from typing import Any

from . import helpers, history, listing, national, validation
from .entries import Conn, Counts, OptText, Record, StrList
from .errors import RuleError, StateError, ValidationError
from .rota import _check_clash, _staff_name, period_detail, shift_detail
from .store import Store

PERIOD_STATUSES = ("draft", "published", "closed", "cancelled")
SHIFT_STATUSES = ("assigned", "cancelled", "completed")
APPROVER_ROLES = validation.LEAD_ROLES


def request_swap(
    store: Store, actor: str, *, shift_id: int, to_staff_id: int, reason: str = ""
) -> Record:
    actor = helpers.require_actor(actor)
    reason = validation.optional_text(reason, "reason")
    with store.write() as conn:
        shift = helpers.get_row(conn, "rota_shifts", shift_id)
        if shift["status"] != "assigned":
            raise StateError(f"shift {shift_id} is {shift['status']}; cannot swap")
        period = helpers.get_row(conn, "rota_periods", int(shift["period_id"]))
        if period["status"] != "published":
            raise StateError("swaps apply to published rota periods; edit draft shifts directly")
        from_staff_id = int(shift["staff_id"])
        if to_staff_id == from_staff_id:
            raise ValidationError("to_staff_id must differ from the shift holder")
        helpers.active_staff(conn, to_staff_id)
        if conn.execute(
            "SELECT id FROM rota_swaps WHERE shift_id = ? AND status = 'requested'", (shift_id,)
        ).fetchone():
            raise RuleError(f"shift {shift_id} already has a pending swap request")
        _check_clash(
            conn,
            to_staff_id,
            date.fromisoformat(str(shift["shift_date"])),
            int(shift["start_minute"]),
            int(shift["end_minute"]),
        )
        swap_id = helpers.insert_fields(
            conn,
            "rota_swaps",
            shift_id=shift_id,
            from_staff_id=from_staff_id,
            to_staff_id=to_staff_id,
            reason=reason,
        )
        helpers.audit(conn, actor, "rota.swap_request", "rota_swaps", swap_id, f"shift {shift_id}")
        return swap_detail(conn, swap_id)


def swap_detail(conn: Conn, swap_id: int, *, as_of: date | None = None) -> Record:
    swap = helpers.row_dict(helpers.get_row(conn, "rota_swaps", swap_id))
    if as_of:
        history.restore(conn, "rota_swaps", swap, as_of)
        if swap["status"] == "requested":
            swap["decision_note"] = ""
    swap["from_staff_name"] = _staff_name(conn, int(swap["from_staff_id"]))
    swap["to_staff_name"] = _staff_name(conn, int(swap["to_staff_id"]))
    swap["shift"] = shift_detail(conn, int(swap["shift_id"]), as_of=as_of)
    return swap


def decide_swap(
    store: Store,
    actor: str,
    swap_id: int,
    *,
    decision: str,
    decided_by_staff_id: int,
    on: object = None,
    note: str = "",
) -> Record:
    actor, decision = helpers.actor_choice(actor, decision, "decision", ("approved", "rejected"))
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    with store.write() as conn:
        swap = helpers.get_row(conn, "rota_swaps", swap_id)
        if swap["status"] != "requested":
            raise StateError(f"swap {swap_id} is {swap['status']}; already decided")
        decider = helpers.active_staff(conn, decided_by_staff_id)
        if decider["role"] not in APPROVER_ROLES:
            raise RuleError("swap decisions need a supervisor or coordinator")
        if decided_by_staff_id in (int(swap["from_staff_id"]), int(swap["to_staff_id"])):
            raise RuleError("a party to the swap cannot decide it")
        if decision == "approved":
            shift = helpers.get_row(conn, "rota_shifts", int(swap["shift_id"]))
            if shift["status"] != "assigned" or int(shift["staff_id"]) != int(
                swap["from_staff_id"]
            ):
                raise StateError("the shift has changed since the swap was requested")
            helpers.active_staff(conn, int(swap["to_staff_id"]))
            _check_clash(
                conn,
                int(swap["to_staff_id"]),
                date.fromisoformat(str(shift["shift_date"])),
                int(shift["start_minute"]),
                int(shift["end_minute"]),
            )
            history.remember(conn, "rota_shifts", shift, day)
            helpers.update_fields(
                conn, "rota_shifts", int(swap["shift_id"]), staff_id=int(swap["to_staff_id"])
            )
        history.remember(conn, "rota_swaps", swap, day)
        helpers.update_fields(
            conn,
            "rota_swaps",
            swap_id,
            status=decision,
            decided_by_staff_id=decided_by_staff_id,
            decided_on=day.isoformat(),
            decision_note=note,
        )
        helpers.audit(conn, actor, "rota.swap_decide", "rota_swaps", swap_id, decision)
        return swap_detail(conn, swap_id)


def _cancel_swap_body(conn: Conn, swap: Record, swap_id: int) -> tuple[Record, str]:
    if swap["status"] != "requested":
        raise StateError(f"swap {swap_id} is {swap['status']}; cannot cancel")
    history.remember(conn, "rota_swaps", swap)
    return {"status": "cancelled"}, ""


cancel_swap = listing.cancel_maker("rota_swaps", "rota.swap_cancel", swap_detail, _cancel_swap_body)


list_periods = listing.detail_lister(
    "rota_periods|starts_on, id|status:str? team:str?",
    period_detail,
    ("choice:status;truthy:team", PERIOD_STATUSES),
)


def list_shifts(
    store: Store,
    *,
    period_id: int | None = None,
    staff_id: int | None = None,
    status: OptText = None,
    as_of: object = None,
) -> list[Record]:
    if status is not None:
        status = validation.require_choice(status, "status", SHIFT_STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    clauses: StrList = []
    params: list[Any] = []
    if period_id is not None:
        helpers.get_row(store.conn, "rota_periods", period_id)
        clauses.append("period_id = ?")
        params.append(period_id)
    if staff_id is not None:
        helpers.get_row(store.conn, "staff", staff_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(
        f"SELECT id FROM rota_shifts {where} ORDER BY shift_date, start_minute, id", params
    ).fetchall()
    shifts = [shift_detail(store.conn, int(r["id"]), as_of=day) for r in rows]
    if staff_id is not None:
        shifts = [s for s in shifts if s["staff_id"] == staff_id]
    if status is not None:
        shifts = [s for s in shifts if s["status"] == status]
    for shift in shifts:
        shift["days_until"] = (date.fromisoformat(str(shift["shift_date"])) - day).days
    return shifts


def _rota_report_body(store: Store, day: date) -> Record:
    periods = [
        period_detail(store.conn, int(r["id"]), as_of=day)
        for r in store.conn.execute("SELECT id FROM rota_periods ORDER BY starts_on, id").fetchall()
    ]
    published = [p for p in periods if p["status"] == "published"]
    current = [p for p in published if str(p["starts_on"]) <= day.isoformat() <= str(p["ends_on"])]
    upcoming = [p for p in published if str(p["starts_on"]) > day.isoformat()]
    stale_drafts = [
        p for p in periods if p["status"] == "draft" and str(p["starts_on"]) <= day.isoformat()
    ]
    gap_periods = [p for p in published if p["gap_days"]]
    pending_swaps = []
    for row in store.conn.execute(
        "SELECT id FROM rota_swaps WHERE substr(created_at,1,10) <= ? ORDER BY id",
        (day.isoformat(),),
    ).fetchall():
        swap = swap_detail(store.conn, int(row["id"]), as_of=day)
        if swap["status"] == "requested":
            pending_swaps.append(swap)
    minutes_by_staff: Counts = {}
    for period in current:
        for shift in period["shifts"]:
            if shift["status"] == "assigned":
                name = str(shift["staff_name"])
                minutes_by_staff[name] = minutes_by_staff.get(name, 0) + int(
                    shift["duration_minutes"]
                )
    return {
        "as_of": day.isoformat(),
        **national.notice("report-rota"),
        "periods": periods,
        "current_periods": current,
        "upcoming_periods": upcoming,
        "stale_drafts": stale_drafts,
        "gap_periods": gap_periods,
        "pending_swaps": pending_swaps,
        "current_minutes_by_staff": minutes_by_staff,
        "totals": {
            **national.notice("report-rota"),
            "periods": len(periods),
            "published": len(published),
            "current": len(current),
            "gap_days": sum(int(p["gap_days"]) for p in gap_periods),
            "pending_swaps": len(pending_swaps),
            "stale_drafts": len(stale_drafts),
        },
    }


rota_report = listing.report_maker(_rota_report_body)


def clone_period(
    store: Store,
    actor: str,
    source_period_id: int,
    *,
    code: str,
    starts_on: object,
    max_period_days: int,
    max_shift_minutes: int,
    title: OptText = None,
) -> Record:
    """Copy a period's shifts into a new draft period at a date offset.

    Cancelled shifts are not copied. Every copied shift is re-checked
    for staff activity, overlap and rest against the whole rota, so a
    clone that would clash fails without creating anything. The
    clinic's current period/shift limits apply exactly as in
    add_period/add_shift: a clone must not smuggle in a period the
    clinic's own limits now refuse.
    """
    max_period_days = validation.require_int(max_period_days, "max_period_days", 1, 3660)
    max_shift_minutes = validation.require_int(max_shift_minutes, "max_shift_minutes", 1, 1440)
    actor, code = helpers.actor_upper(actor, code, "code", 40)
    new_start = validation.parse_date(starts_on, "starts_on")
    with store.write() as conn:
        source = helpers.get_row(conn, "rota_periods", source_period_id)
        offset = new_start - date.fromisoformat(str(source["starts_on"]))
        if offset.days == 0:
            raise ValidationError("cloned period must start on a different date")
        new_end = date.fromisoformat(str(source["ends_on"])) + offset
        if (new_end - new_start).days + 1 > max_period_days:
            raise RuleError(
                f"rota period exceeds the clinic limit max_period_days={max_period_days}"
            )
        if conn.execute("SELECT id FROM rota_periods WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"rota period code {code} already exists")
        overlap = conn.execute(
            "SELECT code FROM rota_periods WHERE team = ?"
            " AND status IN ('draft', 'published') AND starts_on <= ? AND ends_on >= ?",
            (str(source["team"]), new_end.isoformat(), new_start.isoformat()),
        ).fetchone()
        if overlap is not None:
            raise RuleError(
                f"team {source['team']} already has rota period {overlap['code']}"
                " covering these dates"
            )
        shifts = conn.execute(
            "SELECT * FROM rota_shifts WHERE period_id = ? AND status != 'cancelled'"
            " ORDER BY shift_date, start_minute, id",
            (source_period_id,),
        ).fetchall()
        for shift in shifts:
            if int(shift["end_minute"]) - int(shift["start_minute"]) > max_shift_minutes:
                raise RuleError(
                    f"shift exceeds the clinic limit max_shift_minutes={max_shift_minutes}"
                )
            helpers.active_staff(conn, int(shift["staff_id"]))
            _check_clash(
                conn,
                int(shift["staff_id"]),
                date.fromisoformat(str(shift["shift_date"])) + offset,
                int(shift["start_minute"]),
                int(shift["end_minute"]),
            )
        period_id = helpers.insert_fields(
            conn,
            "rota_periods",
            code=code,
            title=title or str(source["title"]),
            team=str(source["team"]),
            starts_on=new_start.isoformat(),
            ends_on=new_end.isoformat(),
            required_per_day=int(source["required_per_day"]),
            note=f"cloned from {source['code']}",
        )
        for shift in shifts:
            helpers.insert_fields(
                conn,
                "rota_shifts",
                period_id=period_id,
                staff_id=int(shift["staff_id"]),
                shift_date=(date.fromisoformat(str(shift["shift_date"])) + offset).isoformat(),
                start_minute=int(shift["start_minute"]),
                end_minute=int(shift["end_minute"]),
                kind=str(shift["kind"]),
                note=str(shift["note"]),
            )
        helpers.audit(
            conn, actor, "rota.period_clone", "rota_periods", period_id, f"from {source['code']}"
        )
        return period_detail(conn, period_id)
