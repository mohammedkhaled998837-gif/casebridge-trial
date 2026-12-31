"""Panel recommendations, expense claims and the involvement report.

A recommendation is a promise the clinic makes back to the panel:
accepting one requires a named owner and a due date, implementing
or rejecting one requires a written response, and proposed items
left unanswered past the clinic's own chosen target surface in
the report and the attention list. Expenses keep participation affordable; larger
claims need a receipt reference before they can even be submitted.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .involvement import (
    EXPENSE_KINDS,
    RECOMMENDATION_CATEGORIES,
    RECOMMENDATION_TRANSITIONS,
    list_panels,
)
from .settings import UserChoiceSettings
from .store import Store


def add_recommendation(
    store: Store,
    actor: str,
    *,
    panel_id: int,
    title: str,
    category: str = "service",
    meeting_id: int | None = None,
    proposed_on: object = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    category = validation.require_choice(category, "category", RECOMMENDATION_CATEGORIES)
    day = validation.require_not_future(
        validation.optional_date(proposed_on, "proposed_on") or date.today(), "proposed_on"
    )
    with store.write() as conn:
        panel = helpers.get_row(conn, "involvement_panels", panel_id)
        if panel["status"] == "closed":
            raise StateError(f"panel {panel_id} is closed")
        if meeting_id is not None:
            meeting = helpers.get_row(conn, "panel_meetings", meeting_id)
            if meeting["panel_id"] != panel_id:
                raise RuleError(f"meeting {meeting_id} belongs to another panel")
            if meeting["status"] != "held":
                raise RuleError("recommendations come from held meetings, not scheduled ones")
        return helpers.insert_row(
            conn,
            actor,
            "panel_recommendations",
            "panel.recommendation_add",
            "panel_id meeting_id title category proposed_on",
            (panel_id, meeting_id, title, category, day.isoformat()),
            audit_detail=title,
        )


def transition_recommendation(
    store: Store,
    actor: str,
    recommendation_id: int,
    *,
    to_status: str,
    owner_staff_id: int | None = None,
    due_on: object = None,
    response: str = "",
    on: object = None,
) -> entries.Record:
    actor, to_status, response = helpers.actor_choice_note(
        actor,
        to_status,
        "to_status",
        tuple(RECOMMENDATION_TRANSITIONS),
        response,
        note_field="response",
        note_max_len=2000,
    )
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        rec = helpers.get_row(conn, "panel_recommendations", recommendation_id)
        if to_status not in RECOMMENDATION_TRANSITIONS[str(rec["status"])]:
            raise StateError(
                f"recommendation {recommendation_id} cannot move {rec['status']} -> {to_status}"
            )
        owner = owner_staff_id if owner_staff_id is not None else rec["owner_staff_id"]
        due_value = due.isoformat() if due else rec["due_on"]
        if to_status in ("accepted", "in_progress"):
            if owner is None:
                raise RuleError("accepting a recommendation requires an owner")
            if due_value is None:
                raise RuleError("accepting a recommendation requires a due date")
            staff = helpers.get_row(conn, "staff", int(owner))
            if not staff["active"]:
                raise RuleError(f"owner {owner} is inactive")
        if to_status in ("implemented", "rejected") and not (response or rec["response"]):
            raise RuleError(f"marking {to_status} requires a written response to the panel")
        decided = rec["decided_on"]
        if to_status in ("accepted", "rejected") and not decided:
            decided = day.isoformat()
        implemented = day.isoformat() if to_status == "implemented" else rec["implemented_on"]
        return helpers.update_row(
            conn,
            actor,
            "panel_recommendations",
            recommendation_id,
            "panel.recommendation_transition",
            "status owner_staff_id due_on response decided_on implemented_on",
            (to_status, owner, due_value, response or rec["response"], decided, implemented),
            audit_detail=to_status,
        )


def _derive_recommendation(rec: entries.Record, day: date) -> None:
    rec.update(
        overdue=bool(
            rec["status"] in ("accepted", "in_progress")
            and rec["due_on"]
            and rec["due_on"] < day.isoformat()
        ),
        unanswered_days=(day - date.fromisoformat(str(rec["proposed_on"]))).days
        if rec["status"] == "proposed"
        else None,
    )


list_recommendations = listing.row_lister(
    "panel_recommendations|proposed_on, id|panel_id:int? status:str? as_of:object",
    "*",
    ("day;parent:panel_id:involvement_panels;choice:status", tuple(RECOMMENDATION_TRANSITIONS)),
    derive=_derive_recommendation,
)


def claim_expense(
    store: Store,
    actor: str,
    *,
    member_id: int,
    amount_cents: int,
    kind: str = "travel",
    meeting_id: int | None = None,
    claimed_on: object = None,
    receipt_ref: str = "",
    choices: UserChoiceSettings,
) -> entries.Record:
    actor, amount_cents = helpers.actor_int(actor, amount_cents, "amount_cents", 1, 10_000_000)
    kind, receipt_ref = helpers.choice_note(
        kind, "kind", EXPENSE_KINDS, receipt_ref, note_field="receipt_ref"
    )
    day = validation.require_not_future(
        validation.optional_date(claimed_on, "claimed_on") or date.today(), "claimed_on"
    )
    if amount_cents >= choices.receipt_threshold_cents and not receipt_ref:
        raise ValidationError(
            f"claims at or over {choices.receipt_threshold_cents} cents require a receipt reference"
        )
    with store.write() as conn:
        member = helpers.get_row(conn, "panel_members", member_id)
        if not member["expenses_eligible"]:
            raise RuleError(f"member {member_id} is not eligible for expenses")
        if member["status"] == "left":
            raise RuleError(f"member {member_id} has left the panel")
        if meeting_id is not None:
            meeting = helpers.get_row(conn, "panel_meetings", meeting_id)
            if meeting["panel_id"] != member["panel_id"]:
                raise RuleError(f"meeting {meeting_id} belongs to another panel")
        return helpers.insert_row(
            conn,
            actor,
            "panel_expenses",
            "panel.expense_claim",
            "member_id meeting_id kind amount_cents claimed_on receipt_ref",
            (member_id, meeting_id, kind, amount_cents, day.isoformat(), receipt_ref),
            audit_detail=kind,
        )


def transition_expense(
    store: Store, actor: str, expense_id: int, *, to_status: str, on: object = None
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("approved", "rejected", "paid"), on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    allowed = {
        "submitted": ("approved", "rejected"),
        "approved": ("paid",),
        "rejected": (),
        "paid": (),
    }
    with store.write() as conn:
        expense = helpers.get_row(conn, "panel_expenses", expense_id)
        if to_status not in allowed[str(expense["status"])]:
            raise StateError(f"expense {expense_id} cannot move {expense['status']} -> {to_status}")
        if (
            to_status == "paid"
            and expense["decided_on"]
            and day.isoformat() < expense["decided_on"]
        ):
            raise ValidationError("paid_on cannot be before the approval date")
        decided = (
            day.isoformat() if to_status in ("approved", "rejected") else expense["decided_on"]
        )
        paid = day.isoformat() if to_status == "paid" else expense["paid_on"]
        return helpers.update_row(
            conn,
            actor,
            "panel_expenses",
            expense_id,
            "panel.expense_transition",
            "status decided_on paid_on",
            (to_status, decided, paid),
            audit_detail=to_status,
        )


list_expenses = listing.row_lister(
    "panel_expenses|claimed_on, id|member_id:int? status:str?",
    "*",
    ("parent:member_id:panel_members;choice:status", ("submitted", "approved", "rejected", "paid")),
)


def involvement_report(
    store: Store, *, as_of: object = None, unanswered_target_days: int | None
) -> entries.Record:
    """Panel report; unanswered is judged only by the clinic's target.

    ``unanswered_target_days`` must be passed explicitly: a number is
    the clinic's choice, and None means unanswered is not assessed.
    The program invents no target of its own.
    """
    if unanswered_target_days is not None:
        unanswered_target_days = validation.require_int(
            unanswered_target_days, "unanswered_target_days", minimum=0, maximum=3650
        )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    panels: list[entries.Record] = []
    for panel in list_panels(store):
        panel_id = int(panel["id"])
        attendance = store.conn.execute(
            "SELECT COALESCE(SUM(a.attended), 0) AS attended, COUNT(*) AS recorded"
            " FROM panel_attendance a JOIN panel_meetings m ON m.id = a.meeting_id"
            " WHERE m.panel_id = ? AND m.status = 'held'",
            (panel_id,),
        ).fetchone()
        recs = list_recommendations(store, panel_id=panel_id, as_of=day)
        by_status: entries.Counts = {}
        for rec in recs:
            by_status[str(rec["status"])] = by_status.get(str(rec["status"]), 0) + 1
        expenses = store.conn.execute(
            "SELECT CASE WHEN e.decided_on > ? THEN 'submitted' "
            "WHEN e.paid_on > ? THEN 'approved' ELSE e.status END AS status,"
            " COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS total"
            " FROM panel_expenses e JOIN panel_members m ON m.id = e.member_id"
            " WHERE m.panel_id = ? AND e.claimed_on <= ? GROUP BY 1",
            (day.isoformat(), day.isoformat(), panel_id, day.isoformat()),
        ).fetchall()
        last_held = panel["last_held_on"]
        anchor = last_held or panel["starts_on"]
        next_due = (
            (
                date.fromisoformat(str(anchor)) + timedelta(days=int(panel["cadence_days"]))
            ).isoformat()
            if anchor
            else None
        )
        panels.append(
            {
                **panel,
                "members_vs_target": f"{panel['active_members']}/{panel['target_members']}",
                "attendance_rate_pct": (
                    round(100 * int(attendance["attended"]) / int(attendance["recorded"]), 1)
                    if attendance["recorded"]
                    else None
                ),
                "next_meeting_due_on": next_due,
                "meeting_overdue": bool(
                    panel["status"] == "active" and next_due and next_due < day.isoformat()
                ),
                "recommendations_by_status": by_status,
                "overdue_recommendations": entries.select(recs, "overdue"),
                "unanswered_recommendations": [
                    r
                    for r in recs
                    if unanswered_target_days is not None
                    and r["unanswered_days"] is not None
                    and r["unanswered_days"] > unanswered_target_days
                ],
                "expenses_by_status": {
                    str(r["status"]): {"count": int(r["n"]), "total_cents": int(r["total"])}
                    for r in expenses
                },
            }
        )
    return {
        "as_of": day.isoformat(),
        "unanswered_target_days": unanswered_target_days,
        "panels": panels,
        "totals": {
            "panels": len(panels),
            "active_panels": helpers.status_count(panels, "active"),
            "active_members": entries.total(panels, "active_members"),
            "overdue_recommendations": sum(len(p["overdue_recommendations"]) for p in panels),
            "unanswered_recommendations": (
                sum(len(p["unanswered_recommendations"]) for p in panels)
                if unanswered_target_days is not None
                else None
            ),
            "meetings_overdue": entries.count(panels, "meeting_overdue"),
        },
    }
