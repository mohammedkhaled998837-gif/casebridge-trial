"""Appraisal carry-over, listings and aggregate report."""

from datetime import date

from . import entries, helpers, listing, validation
from .appraisals import (
    APPRAISAL_STATUSES,
    CYCLE_STATUSES,
    OBJECTIVE_STATUSES,
    RATINGS,
    appraisal_detail,
    cycle_detail,
)
from .errors import RuleError, StateError
from .store import Store


def carry_over_objectives(
    store: Store, actor: str, *, from_appraisal_id: int, to_appraisal_id: int
) -> entries.Record:
    """Copy carried-over objectives into the staff member's next appraisal."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        source = helpers.get_row(conn, "appraisals", from_appraisal_id)
        target = helpers.get_row(conn, "appraisals", to_appraisal_id)
        if int(source["staff_id"]) != int(target["staff_id"]):
            raise RuleError("objectives can only carry over for the same staff member")
        if int(source["cycle_id"]) == int(target["cycle_id"]):
            raise RuleError("carry-over target must be in a different cycle")
        if target["status"] in ("completed", "cancelled"):
            raise StateError(f"appraisal {to_appraisal_id} is {target['status']}")
        carried = conn.execute(
            "SELECT * FROM appraisal_objectives WHERE appraisal_id = ?"
            " AND status = 'carried_over' ORDER BY sort_order, id",
            (from_appraisal_id,),
        ).fetchall()
        if not carried:
            raise RuleError(f"appraisal {from_appraisal_id} has no carried-over objectives")
        existing = {
            str(r["title"]).casefold()
            for r in conn.execute(
                "SELECT title FROM appraisal_objectives WHERE appraisal_id = ?", (to_appraisal_id,)
            ).fetchall()
        }
        weight_total = helpers.sum_rows(
            conn, "weight_pct", "appraisal_objectives WHERE appraisal_id = ?", (to_appraisal_id,)
        )
        copied = 0
        skipped = 0
        for objective in carried:
            if str(objective["title"]).casefold() in existing:
                skipped += 1
                continue
            if weight_total + int(objective["weight_pct"]) > 100:
                skipped += 1
                continue
            sort_order = conn.execute(
                "SELECT COUNT(*) FROM appraisal_objectives WHERE appraisal_id = ?",
                (to_appraisal_id,),
            ).fetchone()[0]
            helpers.insert_fields(
                conn,
                "appraisal_objectives",
                appraisal_id=to_appraisal_id,
                title=str(objective["title"]),
                measure=str(objective["measure"]),
                weight_pct=int(objective["weight_pct"]),
                sort_order=int(sort_order),
            )
            weight_total += int(objective["weight_pct"])
            copied += 1
        helpers.audit(
            conn,
            actor,
            "appraisals.carry_over",
            "appraisals",
            to_appraisal_id,
            f"copied={copied} skipped={skipped}",
        )
        detail = appraisal_detail(conn, to_appraisal_id)
        detail["carried_over_copied"] = copied
        detail["carried_over_skipped"] = skipped
        return detail


def list_cycles(
    store: Store, *, status: str | None = None, as_of: object = None
) -> list[entries.Record]:
    """Cycles whose period had started by the as-of day.

    Each appraisal inside is presented as it stood that day, so a
    review held later does not rewrite the earlier list; a cycle
    whose period starts after the day is not in the list at all.
    """
    if status is not None:
        status = validation.require_choice(status, "status", CYCLE_STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = store.conn.execute(
        "SELECT id FROM appraisal_cycles WHERE period_start <= ? ORDER BY due_on, id",
        (day.isoformat(),),
    ).fetchall()
    cycles = [cycle_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        cycles = [cycle for cycle in cycles if cycle["status"] == status]
    return cycles


list_appraisals = listing.detail_lister(
    "appraisals|cycle_id, id|cycle_id:int? staff_id:int? status:str?",
    appraisal_detail,
    ("choice:status;parent:cycle_id:appraisal_cycles;parent:staff_id:staff", APPRAISAL_STATUSES),
)


def _appraisals_report_body(store: Store, day: date) -> entries.Record:
    cycles = list_cycles(store, as_of=day)
    open_cycles = helpers.select(cycles, "status=open")
    overdue = helpers.select(open_cycles, "overdue")
    unfinished = [
        a
        for c in open_cycles
        for a in c["appraisals"]
        if a["status"] not in ("completed", "cancelled")
    ]
    rating_counts = {rating: 0 for rating in RATINGS}
    objective_counts = {status: 0 for status in OBJECTIVE_STATUSES}
    for cycle in cycles:
        for appraisal in cycle["appraisals"]:
            if appraisal["overall_rating"] in rating_counts:
                rating_counts[str(appraisal["overall_rating"])] += 1
            for objective in appraisal["objectives"]:
                objective_counts[str(objective["status"])] += 1
    return {
        "as_of": day.isoformat(),
        "cycles": [{k: v for k, v in c.items() if k != "appraisals"} for c in cycles],
        "overdue_cycles": [{k: v for k, v in c.items() if k != "appraisals"} for c in overdue],
        "unfinished_appraisals": unfinished,
        "rating_counts": rating_counts,
        "objective_counts": objective_counts,
        "totals": {
            "cycles": len(cycles),
            "open_cycles": len(open_cycles),
            "overdue_cycles": len(overdue),
            "unfinished_appraisals": len(unfinished),
            "completed_appraisals": helpers.total(cycles, "completed"),
            "staff_without_appraisal_open_cycles": sum(
                len(c["staff_without_appraisal"]) for c in open_cycles
            ),
        },
    }


appraisals_report = listing.report_maker(_appraisals_report_body)
