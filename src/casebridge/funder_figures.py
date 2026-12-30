"""Funder pack figures and follow-up queries."""

from datetime import date
from typing import Any

from . import helpers, listing, validation
from .entries import Record
from .errors import RuleError, StateError
from .store import Store

FIGURE_UNITS = ("count", "cents", "bp", "minutes", "days")
QUERY_STATUSES = ("open", "responded", "closed")


def set_figure(
    store: Store,
    actor: str,
    *,
    pack_id: object,
    key: object,
    label: object,
    value: object,
    unit: object = "count",
) -> Record:
    actor, fig_key = helpers.actor_text(actor, key, "key", 80)
    fig_label = validation.require_text(label, "label", max_len=200)
    fig_value = validation.require_int(value, "value", minimum=-(10**12), maximum=10**12)
    fig_unit = validation.require_choice(unit, "unit", FIGURE_UNITS)
    with store.write() as conn:
        pack = helpers.get_row(conn, "funder_report_packs", pack_id)
        if pack["status"] in ("submitted", "accepted"):
            raise StateError(f"cannot change figures of a {pack['status']} pack")
        now = helpers.now_iso()
        # Editing a figure clears its verification: verified numbers
        # must never silently change underneath the verifier.
        conn.execute(
            "INSERT INTO funder_report_figures (pack_id, key, label, value, unit, source,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'manual', ?, ?)"
            " ON CONFLICT (pack_id, key) DO UPDATE SET label = excluded.label,"
            " value = excluded.value, unit = excluded.unit, source = 'manual',"
            " verified_by_staff_id = NULL, verified_on = NULL,"
            " updated_at = excluded.updated_at",
            (pack_id, fig_key, fig_label, fig_value, fig_unit, now, now),
        )
        row = conn.execute(
            "SELECT * FROM funder_report_figures WHERE pack_id = ? AND key = ?", (pack_id, fig_key)
        ).fetchone()
        helpers.audit(
            conn,
            actor,
            "funder.figure_set",
            "funder_report_figures",
            helpers.row_int(row, "id"),
            fig_key,
        )
        return helpers.row_dict(row)


def collect_figures(store: Store, actor: str, pack_id: object) -> Record:
    """Collect aggregate system figures for the pack period.

    Verified figures are never overwritten by a recollect.
    """
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        pack = helpers.get_row(conn, "funder_report_packs", pack_id)
        if pack["status"] in ("submitted", "accepted"):
            raise StateError(f"cannot change figures of a {pack['status']} pack")
        start, end = helpers.row_text(pack, "period_start"), helpers.row_text(pack, "period_end")

        def count(sql: str, params: tuple[Any, ...]) -> int:
            return int(conn.execute(sql, params).fetchone()[0])

        figures = {
            "intakes_received": (
                "Intakes received",
                count(
                    "SELECT COUNT(*) FROM intakes WHERE received_on BETWEEN ? AND ?", (start, end)
                ),
                "count",
            ),
            "matters_opened": (
                "Matters opened",
                count("SELECT COUNT(*) FROM matters WHERE opened_on BETWEEN ? AND ?", (start, end)),
                "count",
            ),
            "matters_closed": (
                "Matters closed",
                count("SELECT COUNT(*) FROM matters WHERE closed_on BETWEEN ? AND ?", (start, end)),
                "count",
            ),
            "sessions_held": (
                "Clinic sessions held",
                count(
                    "SELECT COUNT(*) FROM clinic_sessions WHERE status = 'held'"
                    " AND substr(starts_at, 1, 10) BETWEEN ? AND ?",
                    (start, end),
                ),
                "count",
            ),
            "grant_spend_cents": (
                "Grant spend in period",
                count(
                    "SELECT COALESCE(SUM(amount_cents), 0) FROM grant_expenses"
                    " WHERE grant_id = ? AND voided = 0 AND spent_on BETWEEN ? AND ?",
                    (pack["grant_id"], start, end),
                ),
                "cents",
            ),
            "language_requests_unmet": (
                "Language requests unmet",
                count(
                    "SELECT COUNT(*) FROM language_requests WHERE status = 'unmet'"
                    " AND requested_on BETWEEN ? AND ?",
                    (start, end),
                ),
                "count",
            ),
            "supervision_sessions_held": (
                "Supervision sessions held",
                count(
                    "SELECT COUNT(*) FROM supervision_sessions WHERE status = 'held'"
                    " AND held_on BETWEEN ? AND ?",
                    (start, end),
                ),
                "count",
            ),
        }
        now = helpers.now_iso()
        collected, skipped = [], []
        for key, (label, value, unit) in figures.items():
            existing = conn.execute(
                "SELECT * FROM funder_report_figures WHERE pack_id = ? AND key = ?", (pack_id, key)
            ).fetchone()
            if existing is not None and existing["verified_by_staff_id"] is not None:
                skipped.append(key)
                continue
            conn.execute(
                "INSERT INTO funder_report_figures (pack_id, key, label, value, unit,"
                " source, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'system', ?, ?)"
                " ON CONFLICT (pack_id, key) DO UPDATE SET label = excluded.label,"
                " value = excluded.value, unit = excluded.unit, source = 'system',"
                " updated_at = excluded.updated_at",
                (pack_id, key, label, value, unit, now, now),
            )
            collected.append(key)
        helpers.audit(
            conn,
            actor,
            "funder.figures_collected",
            "funder_report_packs",
            helpers.row_int(pack, "id"),
            f"collected={len(collected)} skipped={len(skipped)}",
        )
        return {
            "pack_id": helpers.row_int(pack, "id"),
            "collected": collected,
            "skipped_verified": skipped,
        }


def verify_figure(
    store: Store, actor: str, figure_id: object, *, verified_by_staff_id: object, on: object = None
) -> Record:
    actor, day = helpers.actor_day(actor, on, "on")
    with store.write() as conn:
        row = helpers.get_row(conn, "funder_report_figures", figure_id)
        pack = helpers.get_row(conn, "funder_report_packs", helpers.row_int(row, "pack_id"))
        verifier = helpers.get_row(conn, "staff", verified_by_staff_id)
        if pack["prepared_by_staff_id"] is not None and helpers.row_int(
            pack, "prepared_by_staff_id"
        ) == int(verifier["id"]):
            raise RuleError("the pack preparer cannot verify its figures")
        helpers.update_fields(
            conn,
            "funder_report_figures",
            figure_id,
            verified_by_staff_id=verified_by_staff_id,
            verified_on=day,
        )
        helpers.audit(
            conn,
            actor,
            "funder.figure_verified",
            "funder_report_figures",
            helpers.row_int(row, "id"),
        )
        return helpers.row_dict(helpers.get_row(conn, "funder_report_figures", figure_id))


list_figures = listing.row_lister(
    "funder_report_figures|pack_id, key|pack_id:object", "*", "eq:pack_id"
)


def add_query(
    store: Store,
    actor: str,
    *,
    pack_id: object,
    question: object,
    raised_on: object = None,
    due_on: object = None,
) -> Record:
    actor, text = helpers.actor_text(actor, question, "question")
    raised = validation.optional_date(raised_on, "raised_on") or date.today()
    due = validation.optional_date(due_on, "due_on")
    if due and due < raised:
        raise RuleError("query due_on is before raised_on")
    with store.write() as conn:
        pack = helpers.get_row(conn, "funder_report_packs", pack_id)
        if pack["status"] not in ("in_review", "submitted", "returned"):
            raise StateError("funder queries attach to a pack in review or submitted")
        return helpers.insert_row(
            conn,
            actor,
            "funder_report_queries",
            "funder.query_added",
            "pack_id question raised_on due_on",
            (pack_id, text, raised, due if due else None),
        )


def transition_query(
    store: Store,
    actor: str,
    query_id: object,
    *,
    to_status: object,
    response: object = "",
    on: object = None,
) -> Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", QUERY_STATUSES)
    resp = validation.optional_text(response, "response")
    day = validation.optional_date(on, "on") or date.today()
    with store.write() as conn:
        row = helpers.get_row(conn, "funder_report_queries", query_id)
        current = helpers.row_text(row, "status")
        allowed = helpers.transitions("open>responded,closed;responded>closed,open;closed>")
        helpers.check_transition(current, allowed, status, "funder query")
        if status == "responded" and not (resp or row["response"]):
            raise RuleError("responding to a funder query requires a response")
        helpers.update_fields(
            conn,
            "funder_report_queries",
            query_id,
            status=status,
            response=resp or row["response"],
            responded_on=day if status == "responded" else row["responded_on"],
        )
        helpers.audit(
            conn,
            actor,
            "funder.query_transition",
            "funder_report_queries",
            helpers.row_int(row, "id"),
            status,
        )
        return helpers.row_dict(helpers.get_row(conn, "funder_report_queries", query_id))


def list_queries(
    store: Store, *, pack_id: object = None, status: object = None, as_of: object = None
) -> list[Record]:
    day = validation.optional_date(as_of, "as_of") or date.today()
    sql = "SELECT * FROM funder_report_queries WHERE 1 = 1"
    params: list[Any] = []
    if pack_id is not None:
        sql += " AND pack_id = ?"
        params.append(pack_id)
    if status is not None:
        sql += " AND status = ?"
        params.append(validation.require_choice(status, "status", QUERY_STATUSES))
    rows = store.conn.execute(sql + " ORDER BY raised_on, id", params).fetchall()
    result = []
    for row in rows:
        entry = helpers.row_dict(row)
        entry["overdue"] = bool(
            entry["status"] == "open" and entry["due_on"] and entry["due_on"] < day.isoformat()
        )
        result.append(entry)
    return result
