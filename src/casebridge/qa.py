"""Quality-assurance case-file reviews (administrative checklist).

A review samples a matter file against a fixed administrative
checklist — identity and conflict records present, documents filed,
deadlines tracked, communications logged, closure paperwork complete.
It judges file hygiene, never the merits of a case or the quality of
legal advice. The reviewer must not be the matter lead, so reviews
stay independent. Failed items require corrective actions with an
owner and due date before the review can close.
"""

from datetime import date
from typing import Any

from . import helpers, validation
from .declared import label_map
from .entries import OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

DEFAULT_CHECKLIST: dict[str, str] = label_map(
    """
identity_recorded: Client identity and contact details recorded
conflict_check: Conflict check recorded with outcome
eligibility_recorded: Eligibility assessment recorded
documents_filed: Documents filed and checklist up to date
deadlines_tracked: Deadlines recorded and current
communications_logged: Client communications logged
interpreter_recorded: Interpreter needs recorded where relevant
supervision_noted: Supervision or file-review notes present
closure_paperwork: Closure/outcome paperwork complete where closed
retention_set: Retention category assigned
    """
)

OPEN_REVIEW_STATUSES = ("scheduled", "in_progress", "action_required")


def schedule_review(
    store: Store,
    actor: str,
    *,
    matter_id: int,
    reviewer_id: int,
    scheduled_on: object,
    review_type: str = "file_review",
) -> Record:
    actor, review_type = helpers.actor_choice(
        actor, review_type, "review_type", validation.QA_REVIEW_TYPES
    )
    scheduled = validation.parse_date(scheduled_on, "scheduled_on")
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        reviewer = helpers.get_row(conn, "staff", reviewer_id)
        if not reviewer["active"]:
            raise RuleError(f"staff {reviewer_id} is inactive")
        if matter["lead_staff_id"] == reviewer_id:
            raise RuleError("reviewer must not be the matter lead (independence)")
        open_existing = helpers.first_row(
            conn,
            "SELECT id FROM qa_reviews WHERE matter_id = ? AND status IN"
            " ('scheduled', 'in_progress', 'action_required')",
            (matter_id,),
        )
        if open_existing:
            raise RuleError(f"matter {matter_id} already has open QA review {open_existing['id']}")
        review_id = helpers.insert_fields(
            conn,
            "qa_reviews",
            "matter_id reviewer_id review_type scheduled_on",
            (matter_id, reviewer_id, review_type, scheduled.isoformat()),
        )
        for key, label in DEFAULT_CHECKLIST.items():
            helpers.insert_fields(
                conn, "qa_review_items", "review_id item_key label", (review_id, key, label)
            )
        helpers.audit(conn, actor, "qa.schedule", "qa_reviews", review_id, f"matter={matter_id}")
        return get_review(store, review_id)


def get_review(store: Store, review_id: int) -> Record:
    conn = store.conn
    review = helpers.fetch_dict(conn, "qa_reviews", review_id)
    review["items"] = helpers.select_rows(
        conn, "qa_review_items WHERE review_id = ? ORDER BY id", (review_id,)
    )
    review["actions"] = helpers.select_rows(
        conn, "qa_actions WHERE review_id = ? ORDER BY due_on, id", (review_id,)
    )
    counts = {"pass": 0, "fail": 0, "not_applicable": 0, "pending": 0}
    for item in review["items"]:
        counts[str(item["result"])] += 1
    review["item_counts"] = counts
    scored = counts["pass"] + counts["fail"]
    review["pass_rate"] = round(counts["pass"] / scored, 4) if scored else None
    return review


def list_reviews(
    store: Store,
    *,
    status: object = None,
    reviewer_id: int | None = None,
    matter_id: int | None = None,
) -> list[Record]:
    wanted = (
        validation.require_choice(status, "status", validation.QA_REVIEW_STATUSES)
        if status is not None
        else None
    )
    rows = helpers.query_dicts(
        store.conn,
        "SELECT r.*, m.issue_area FROM qa_reviews r"
        " JOIN matters m ON m.id = r.matter_id ORDER BY r.scheduled_on, r.id",
    )
    return [
        row
        for row in rows
        if (wanted is None or row["status"] == wanted)
        and (reviewer_id is None or row["reviewer_id"] == reviewer_id)
        and (matter_id is None or row["matter_id"] == matter_id)
    ]


def record_item(
    store: Store,
    actor: str,
    review_id: int,
    *,
    item_key: str,
    result: str,
    note: str = "",
    on: object = None,
) -> Record:
    actor, result = helpers.actor_choice(actor, result, "result", validation.QA_ITEM_RESULTS)
    if result == "pending":
        raise ValidationError("result must be pass, fail, or not_applicable")
    item_key = validation.require_text(item_key, "item_key", max_len=80)
    day = (
        validation.require_not_future(validation.parse_date(on, "on"), "on")
        if on is not None
        else date.today()
    )
    with store.write() as conn:
        review = helpers.fetch_status(
            conn, "qa_reviews", review_id, "scheduled|in_progress", "QA review"
        )
        item = helpers.first_row(
            conn,
            "SELECT id FROM qa_review_items WHERE review_id = ? AND item_key = ?",
            (review_id, item_key),
        )
        if item is None:
            raise ValidationError(f"unknown checklist item: {item_key}")
        helpers.update_fields(
            conn,
            "qa_review_items",
            item["id"],
            "result note",
            (result, validation.optional_text(note, "note")),
        )
        if review["status"] == "scheduled":
            helpers.update_fields(
                conn, "qa_reviews", review_id, "status started_on", ("in_progress", day.isoformat())
            )
        helpers.audit(conn, actor, "qa.item", "qa_reviews", review_id, f"{item_key}={result}")
        return get_review(store, review_id)


def add_action(
    store: Store, actor: str, review_id: int, *, description: str, owner_id: int, due_on: object
) -> Record:
    actor, description = helpers.actor_text(actor, description, "description", 500)
    due = validation.parse_date(due_on, "due_on")
    with store.write() as conn:
        review = helpers.get_row(conn, "qa_reviews", review_id)
        if review["status"] in ("completed", "closed"):
            raise StateError(f"QA review {review_id} is {review['status']}")
        owner = helpers.get_row(conn, "staff", owner_id)
        if not owner["active"]:
            raise RuleError(f"staff {owner_id} is inactive")
        action_id = helpers.insert_fields(
            conn,
            "qa_actions",
            "review_id description owner_id due_on",
            (review_id, description, owner_id, due.isoformat()),
        )
        helpers.audit(conn, actor, "qa.action_add", "qa_actions", action_id, f"review={review_id}")
        return helpers.fetch_dict(conn, "qa_actions", action_id)


def complete_action(
    store: Store, actor: str, action_id: int, *, completed_on: object, note: str = ""
) -> Record:
    actor, completed = helpers.actor_date(actor, completed_on, "completed_on")
    validation.require_not_future(completed, "completed_on")
    with store.write() as conn:
        helpers.fetch_status(conn, "qa_actions", action_id, "open", "QA action")
        helpers.update_fields(
            conn,
            "qa_actions",
            action_id,
            "status completed_on completion_note",
            ("completed", completed.isoformat(), validation.optional_text(note, "note")),
        )
        helpers.audit(conn, actor, "qa.action_complete", "qa_actions", action_id)
        return helpers.fetch_dict(conn, "qa_actions", action_id)


def complete_review(
    store: Store,
    actor: str,
    review_id: int,
    *,
    overall: str,
    completed_on: object,
    summary: str = "",
) -> Record:
    """Finish scoring. Failures move the review to action_required."""
    actor, overall = helpers.actor_choice(actor, overall, "overall", validation.QA_OVERALL)
    completed = validation.require_not_future(
        validation.parse_date(completed_on, "completed_on"), "completed_on"
    )
    with store.write() as conn:
        helpers.fetch_status(conn, "qa_reviews", review_id, "scheduled|in_progress", "QA review")
        pending = conn.execute(
            "SELECT item_key FROM qa_review_items WHERE review_id = ? AND result = 'pending'",
            (review_id,),
        ).fetchall()
        if pending:
            keys = ", ".join(row["item_key"] for row in pending)
            raise RuleError(f"checklist items still pending: {keys}")
        fails = helpers.row_count(
            conn, "qa_review_items WHERE review_id = ? AND result = 'fail'", (review_id,)
        )
        if fails:
            actions = helpers.row_count(conn, "qa_actions WHERE review_id = ?", (review_id,))
            if not actions:
                raise RuleError(f"{fails} failed item(s) require at least one corrective action")
            status = "action_required"
        else:
            status = "completed"
        conn.execute(
            "UPDATE qa_reviews SET status = ?, overall = ?, completed_on = ?, summary = ?,"
            " started_on = COALESCE(started_on, ?), updated_at = ? WHERE id = ?",
            (
                status,
                overall,
                completed.isoformat(),
                validation.optional_text(summary, "summary"),
                completed.isoformat(),
                helpers.now_iso(),
                review_id,
            ),
        )
        helpers.audit(conn, actor, "qa.complete", "qa_reviews", review_id, f"{overall}/{status}")
        return get_review(store, review_id)


def close_review(store: Store, actor: str, review_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        helpers.fetch_status(
            conn, "qa_reviews", review_id, "completed|action_required", "QA review"
        )
        open_actions = helpers.row_count(
            conn, "qa_actions WHERE review_id = ? AND status = 'open'", (review_id,)
        )
        if open_actions:
            raise RuleError(f"{open_actions} corrective action(s) still open")
        helpers.update_fields(conn, "qa_reviews", review_id, "status", ("closed",))
        helpers.audit(conn, actor, "qa.close", "qa_reviews", review_id)
        return get_review(store, review_id)


def _present_review_as_of(review: Record, day: date, actions: list[Record]) -> Record | None:
    """The review as it stood on ``day``, or None if not yet scheduled.

    Starting and completing carry their own dates, so a review
    completed after the day was still scheduled or in progress on it
    and its overall verdict had not been given. Closing carries no
    date of its own: a closed review whose corrective action was
    completed after the day cannot have closed by the day (closing
    refuses while an action is open), so it reads as
    ``action_required``; otherwise the closed status stands, as no
    recorded day says otherwise. Item results carry no recording
    date, so they stand as recorded for reviews present on the day.
    """
    if str(review["scheduled_on"]) > day.isoformat():
        return None
    entry = dict(review)
    if entry["started_on"] and str(entry["started_on"]) > day.isoformat():
        entry["started_on"] = None
    if entry["completed_on"] and str(entry["completed_on"]) > day.isoformat():
        entry["completed_on"] = None
        entry["overall"] = ""
        entry["summary"] = ""
        entry["status"] = "in_progress" if entry["started_on"] else "scheduled"
    elif entry["status"] == "closed" and any(
        action["completed_on"] and str(action["completed_on"]) > day.isoformat()
        for action in actions
    ):
        entry["status"] = "action_required"
    return entry


def _present_action_as_of(action: Record, day: date) -> Record:
    """The corrective action as it stood on ``day``.

    An action completed after the day was still open on it, with no
    completion date or note yet.
    """
    entry = dict(action)
    if entry["completed_on"] and str(entry["completed_on"]) > day.isoformat():
        entry["status"] = "open"
        entry["completed_on"] = None
        entry["completion_note"] = ""
    return entry


def _qa_report_body(store: Store, day: date) -> Record:
    conn = store.conn
    actions = helpers.query_dicts(
        conn,
        "SELECT a.*, r.matter_id FROM qa_actions a JOIN qa_reviews r ON r.id = a.review_id"
        " ORDER BY a.due_on, a.id",
    )
    actions_by_review: dict[int, list[Record]] = {}
    for action in actions:
        actions_by_review.setdefault(int(action["review_id"]), []).append(action)
    reviews = []
    for row in helpers.select_rows(conn, "qa_reviews ORDER BY scheduled_on, id"):
        entry = _present_review_as_of(row, day, actions_by_review.get(int(row["id"]), []))
        if entry is not None:
            reviews.append(entry)
    by_status: dict[str, int] = {}
    for entry in reviews:
        by_status[str(entry["status"])] = by_status.get(str(entry["status"]), 0) + 1
    present_ids = {int(entry["id"]) for entry in reviews}
    item_results: dict[str, int] = {}
    for item in helpers.select_rows(conn, "qa_review_items ORDER BY id"):
        if int(item["review_id"]) in present_ids:
            result = str(item["result"])
            item_results[result] = item_results.get(result, 0) + 1
    scored = item_results.get("pass", 0) + item_results.get("fail", 0)
    overdue_actions = [
        presented
        for action in actions
        if int(action["review_id"]) in present_ids
        and str(action["due_on"]) < day.isoformat()
        and (presented := _present_action_as_of(action, day))["status"] == "open"
    ]
    overdue_reviews = [
        entry
        for entry in reviews
        if entry["status"] in ("scheduled", "in_progress")
        and str(entry["scheduled_on"]) < day.isoformat()
    ]
    by_issue = helpers.query_dicts(
        conn,
        "SELECT m.issue_area, COUNT(*) AS reviews,"
        " SUM(CASE WHEN r.overall IN ('needs_improvement', 'unsatisfactory')"
        " THEN 1 ELSE 0 END) AS below_standard"
        " FROM qa_reviews r JOIN matters m ON m.id = r.matter_id"
        " WHERE r.completed_on IS NOT NULL AND r.completed_on <= ?"
        " GROUP BY m.issue_area ORDER BY m.issue_area",
        (day.isoformat(),),
    )
    unreviewed = helpers.query_dicts(
        conn,
        "SELECT m.id, m.issue_area, m.opened_on FROM matters m"
        " WHERE m.opened_on <= ?"
        " AND (m.status = 'open' OR (m.closed_on IS NOT NULL AND m.closed_on > ?))"
        " AND NOT EXISTS"
        " (SELECT 1 FROM qa_reviews r WHERE r.matter_id = m.id AND r.scheduled_on <= ?)"
        " ORDER BY m.opened_on LIMIT 50",
        (day.isoformat(), day.isoformat(), day.isoformat()),
    )
    return {
        "as_of": day.isoformat(),
        "reviews_by_status": by_status,
        "item_results": item_results,
        "pass_rate": round(item_results.get("pass", 0) / scored, 4) if scored else None,
        "overdue_actions": overdue_actions,
        "overdue_reviews": overdue_reviews,
        "by_issue_area": by_issue,
        "open_matters_never_reviewed": unreviewed,
    }


def qa_report(store: Store, *, as_of: object = None) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    return _qa_report_body(store, day)


def schedule_sample(
    store: Store,
    actor: str,
    *,
    reviewer_id: int,
    scheduled_on: object,
    limit: int = 10,
    issue_area: OptText = None,
    review_type: str = "file_review",
) -> Record:
    """Schedule reviews for the oldest open matters lacking one.

    Deterministic sampling (oldest opened first) so a QA cycle is
    reproducible and auditable; matters led by the reviewer are
    skipped and reported, never silently assigned.
    """
    actor = helpers.require_actor(actor)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValidationError("limit must be between 1 and 100")
    clauses = [
        "m.status = 'open'",
        "NOT EXISTS (SELECT 1 FROM qa_reviews r WHERE r.matter_id = m.id"
        " AND r.status IN ('scheduled', 'in_progress', 'action_required'))",
    ]
    params: list[Any] = []
    if issue_area is not None:
        from .validation import ISSUE_AREAS

        clauses.append("m.issue_area = ?")
        params.append(validation.require_choice(issue_area, "issue_area", ISSUE_AREAS))
    rows = store.conn.execute(
        f"SELECT m.id, m.lead_staff_id FROM matters m WHERE {' AND '.join(clauses)}"
        " ORDER BY m.opened_on, m.id",
        params,
    ).fetchall()
    scheduled: list[int] = []
    skipped_own: list[int] = []
    for row in rows:
        if len(scheduled) >= limit:
            break
        if row["lead_staff_id"] == reviewer_id:
            skipped_own.append(int(row["id"]))
            continue
        review = schedule_review(
            store,
            actor,
            matter_id=int(row["id"]),
            reviewer_id=reviewer_id,
            scheduled_on=scheduled_on,
            review_type=review_type,
        )
        scheduled.append(int(review["id"]))
    return {
        "scheduled_review_ids": scheduled,
        "scheduled": len(scheduled),
        "skipped_own_matters": skipped_own,
        "candidates": len(rows),
    }


def add_custom_item(
    store: Store, actor: str, review_id: int, *, item_key: str, label: str
) -> Record:
    """Add a clinic-specific checklist item to an open review."""
    actor, item_key = helpers.actor_text(actor, item_key, "item_key", 80)
    if not all(c.islower() or c.isdigit() or c == "_" for c in item_key):
        raise ValidationError("item_key must be lowercase letters, digits, or underscores")
    label = validation.require_text(label, "label")
    with store.write() as conn:
        helpers.fetch_status(conn, "qa_reviews", review_id, "scheduled|in_progress", "QA review")
        existing = helpers.first_row(
            conn,
            "SELECT id FROM qa_review_items WHERE review_id = ? AND item_key = ?",
            (review_id, item_key),
        )
        if existing:
            raise RuleError(f"checklist item {item_key} already exists on review {review_id}")
        helpers.insert_fields(
            conn, "qa_review_items", "review_id item_key label", (review_id, item_key, label)
        )
        helpers.audit(conn, actor, "qa.item_add", "qa_reviews", review_id, item_key)
        return get_review(store, review_id)
