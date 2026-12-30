"""IT access reviews, deprovisioning sweep and the IT access report."""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .it_access import _renewal_window, list_grants, list_systems
from .store import Store

REVIEW_STATUSES = validation.COMPLETION_STATUSES


def _review_flags(conn: Conn, review: Record, day: date, review_id: int) -> None:
    items = helpers.query_dicts(
        conn,
        "SELECT i.*, g.staff_id AS staff_id, g.access_level AS access_level,"
        " g.status AS grant_status, s.name AS staff_name"
        " FROM access_review_items i"
        " JOIN system_access_grants g ON g.id = i.grant_id"
        " JOIN staff s ON s.id = g.staff_id"
        " WHERE i.review_id = ? ORDER BY i.id",
        (review_id,),
    )
    review["items"] = items
    review["pending_items"] = sum(1 for i in items if i["decision"] == "pending")
    review["revoke_items"] = sum(1 for i in items if i["decision"] == "revoke")
    review["overdue"] = bool(
        review["status"] == "open" and date.fromisoformat(helpers.row_text(review, "due_on")) < day
    )
    helpers.add_names(conn, review, "system_name=it_systems:system_id")


review_detail = listing.detail_maker("access_reviews", _review_flags, id_name="review_id")


def create_review(
    store: Store, actor: str, *, system_id: int, reviewer_staff_id: int, due_on: object
) -> Record:
    actor, due = helpers.actor_date(actor, due_on, "due_on")
    with store.write() as conn:
        system = helpers.get_row(conn, "it_systems", system_id)
        if system["status"] == "retired":
            raise StateError(f"system {system_id} is retired; no access review is needed")
        helpers.active_staff(conn, reviewer_staff_id)
        if (
            system["owner_staff_id"] is not None
            and helpers.row_int(system, "owner_staff_id") == reviewer_staff_id
        ):
            raise RuleError("the system owner cannot review their own system's access")
        if helpers.first_row(
            conn,
            "SELECT id FROM access_reviews WHERE system_id = ? AND status = 'open'",
            (system_id,),
        ):
            raise RuleError("an access review is already open for this system")
        review_id = helpers.insert_fields(
            conn,
            "access_reviews",
            system_id=system_id,
            reviewer_staff_id=reviewer_staff_id,
            due_on=due,
        )
        grants = conn.execute(
            "SELECT id FROM system_access_grants WHERE system_id = ? AND status = 'active'"
            " ORDER BY id",
            (system_id,),
        ).fetchall()
        for grant in grants:
            helpers.insert_fields(
                conn,
                "access_review_items",
                review_id=review_id,
                grant_id=helpers.row_int(grant, "id"),
            )
        return audited(
            conn, actor, "it_access.review.create", "access_reviews", review_id, review_detail
        )


def decide_review_item(
    store: Store, actor: str, item_id: int, *, decision: str, on: object = None, note: str = ""
) -> Record:
    actor, decision, day = helpers.choice_day_inputs(
        actor, decision, ("keep", "revoke"), on, "decision/on"
    )
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if decision == "revoke" and not note:
        raise ValidationError("a revoke decision needs a note")
    with store.write() as conn:
        item = helpers.get_row(conn, "access_review_items", item_id)
        review = helpers.get_row(conn, "access_reviews", helpers.row_int(item, "review_id"))
        if review["status"] != "open":
            raise StateError(f"access review {int(review['id'])} is {review['status']}")
        helpers.update_audited(
            conn,
            actor,
            "access_review_items",
            item_id,
            "it_access.review.decide",
            decision=decision,
            decided_on=day,
            note=note,
            audit_detail=decision,
        )
        return review_detail(conn, helpers.row_int(review, "id"), as_of=day)


def resolve_review(
    store: Store, actor: str, review_id: int, *, to_status: str, on: object = None, note: str = ""
) -> Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("completed", "cancelled"), on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if to_status == "cancelled" and not note:
        raise ValidationError("cancelling an access review needs a note")
    with store.write() as conn:
        review = helpers.get_row(conn, "access_reviews", review_id)
        if review["status"] != "open":
            raise StateError(f"access review {review_id} is {review['status']}")
        if to_status == "completed":
            pending = helpers.row_count(
                conn,
                "access_review_items WHERE review_id = ? AND decision = 'pending'",
                (review_id,),
            )
            if pending:
                raise RuleError(f"{pending} undecided item(s) block completing this review")
            revokes = conn.execute(
                "SELECT grant_id FROM access_review_items"
                " WHERE review_id = ? AND decision = 'revoke'",
                (review_id,),
            ).fetchall()
            for row in revokes:
                conn.execute(
                    "UPDATE system_access_grants SET status = 'revoked', revoked_on = ?,"
                    " revoke_reason = 'access review', updated_at = ?"
                    " WHERE id = ? AND status = 'active'",
                    (day.isoformat(), helpers.now_iso(), helpers.row_int(row, "grant_id")),
                )
            helpers.update_fields(
                conn, "it_systems", helpers.row_int(review, "system_id"), last_review_on=day
            )
        conn.execute(
            "UPDATE access_reviews SET status = ?,"
            " completed_on = CASE WHEN ? = 'completed' THEN ? ELSE completed_on END,"
            " outcome_note = ?, updated_at = ? WHERE id = ?",
            (to_status, to_status, day.isoformat(), note, helpers.now_iso(), review_id),
        )
        helpers.audit(conn, actor, f"it_access.review.{to_status}", "access_reviews", review_id, "")
        return review_detail(conn, review_id, as_of=day)


list_reviews = listing.detail_lister(
    "access_reviews|due_on, id|system_id:int? status:str? as_of:object",
    review_detail,
    (
        ("day", "as_of"),
        ("eq", "system_id", "system_id"),
        ("choice", "status", "status", REVIEW_STATUSES),
    ),
)


def deprovision_staff(
    store: Store, actor: str, *, staff_id: int, reason: str, on: object = None
) -> Record:
    """Revoke every active grant a staff member holds, in one sweep.

    The leaver process: one call, every system, each revocation
    audit-logged. Idempotent for a staff member with no live grants.
    """
    actor, reason = helpers.actor_text(actor, reason, "reason")
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        staff = helpers.get_row(conn, "staff", staff_id)
        rows = conn.execute(
            "SELECT g.id AS id, s.name AS system_name FROM system_access_grants g"
            " JOIN it_systems s ON s.id = g.system_id"
            " WHERE g.staff_id = ? AND g.status = 'active' ORDER BY g.id",
            (staff_id,),
        ).fetchall()
        for row in rows:
            helpers.update_fields(
                conn,
                "system_access_grants",
                helpers.row_int(row, "id"),
                status="revoked",
                revoked_on=day,
                revoke_reason=reason,
            )
            helpers.audit(
                conn,
                actor,
                "it_access.deprovision",
                "system_access_grants",
                helpers.row_int(row, "id"),
                "",
            )
        return {
            "staff_id": staff_id,
            "staff_name": helpers.row_text(staff, "name"),
            "revoked": len(rows),
            "systems": [helpers.row_text(r, "system_name") for r in rows],
            "on": day.isoformat(),
        }


def it_access_report(
    store: Store, *, as_of: object = None, renewal_window_days: int | None
) -> Record:
    """IT access report; renewal due-soon judged only by the clinic.

    ``renewal_window_days`` must be passed explicitly: a number is
    the clinic's own choice, and None means due-soon is not
    assessed. The program invents no window of its own.
    """
    renewal_window_days = _renewal_window(renewal_window_days)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    systems = list_systems(store, as_of=day, renewal_window_days=renewal_window_days)
    grants = list_grants(store, as_of=day)
    reviews = list_reviews(store, as_of=day)
    active_systems = helpers.matching(systems, "status", "active")
    return {
        "as_of": day.isoformat(),
        "renewal_window_days": renewal_window_days,
        "totals": {
            "systems": len(systems),
            "active_systems": len(active_systems),
            "critical_systems": sum(1 for s in active_systems if s["criticality"] == "critical"),
            "systems_without_owner": sum(1 for s in active_systems if s["owner_staff_id"] is None),
            "annual_cost_cents": helpers.field_sum(active_systems, "annual_cost_cents"),
            **helpers.flag_totals(systems, "renewal_due renewal_overdue review_overdue"),
            "active_grants": helpers.status_count(grants, "active"),
            "admin_grants": sum(
                1 for g in grants if g["status"] == "active" and g["access_level"] == "admin"
            ),
            "inactive_staff_grants": sum(
                1 for g in grants if g["status"] == "active" and not g["staff_active"]
            ),
            "expiry_overdue_grants": helpers.count(grants, "expiry_overdue"),
            "open_reviews": helpers.status_count(reviews, "open"),
            "overdue_reviews": helpers.count(reviews, "overdue"),
        },
        "renewal_due": [s for s in systems if s["renewal_due"] or s["renewal_overdue"]],
        "review_overdue": helpers.flagged(systems, "review_overdue"),
        "inactive_staff_grants": [
            g for g in grants if g["status"] == "active" and not g["staff_active"]
        ],
        "expiry_overdue_grants": helpers.flagged(grants, "expiry_overdue"),
        "open_reviews": helpers.matching(reviews, "status", "open"),
        "systems": systems,
    }
