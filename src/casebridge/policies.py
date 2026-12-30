"""Policy and procedure register: document control and read receipts.

Operations only. A policy here is the clinic's own procedure document
tracked by code and version: who owns it, who approved it (never the
owner), when it takes effect, when review is due, and which staff
have acknowledged the current version. Approving a new version of a
code supersedes the previously active version of that code.
"""

import re
from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

POLICY_CATEGORIES = tuple(
    "operations safeguarding data_protection finance people quality other".split()
)
POLICY_STATUSES = ("draft", "in_review", "active", "superseded", "retired")
APPROVER_ROLES = validation.LEAD_ROLES
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,39}$")


def _active_staff_ids(conn: Conn) -> list[int]:
    return [
        int(r[0])
        for r in conn.execute("SELECT id FROM staff WHERE active = 1 ORDER BY id").fetchall()
    ]


def _policy_flags(conn: Conn, policy: Record, day: date, policy_id: int) -> None:
    acks = helpers.select_rows(
        conn,
        "policy_acknowledgements WHERE policy_id = ? ORDER BY acknowledged_on, id",
        (policy_id,),
    )
    policy["acknowledgements"] = acks
    active_ids = _active_staff_ids(conn)
    acked_ids = {int(a["staff_id"]) for a in acks}
    policy["acknowledged_count"] = len(acked_ids & set(active_ids))
    policy["active_staff_count"] = len(active_ids)
    policy["acknowledgement_pct"] = (
        round(100.0 * policy["acknowledged_count"] / len(active_ids), 1) if active_ids else None
    )
    policy["outstanding_staff_ids"] = [i for i in active_ids if i not in acked_ids]
    review_due = policy["review_due_on"]
    policy["review_overdue"] = bool(
        policy["status"] == "active" and review_due and date.fromisoformat(str(review_due)) < day
    )
    policy["review_due_soon"] = bool(
        policy["status"] == "active"
        and review_due
        and day <= date.fromisoformat(str(review_due)) <= day + timedelta(days=30)
    )


policy_detail = listing.detail_maker("policies", _policy_flags, id_name="policy_id")


def add_policy(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    category: str = "operations",
    version_label: str = "1.0",
    owner_staff_id: int | None = None,
    summary: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    if not CODE_RE.match(code):
        raise ValidationError("code must be letters, digits, '-' or '_' (2-40 characters)")
    title = validation.require_text(title, "title")
    category = validation.require_choice(category, "category", POLICY_CATEGORIES)
    version_label = validation.require_text(version_label, "version_label", max_len=20)
    summary = validation.optional_text(summary, "summary", max_len=2000)
    with store.write() as conn:
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            if not owner["active"]:
                raise RuleError(f"staff {owner_staff_id} is inactive")
        duplicate = conn.execute(
            "SELECT id FROM policies WHERE code = ? AND version_label = ?", (code, version_label)
        ).fetchone()
        if duplicate is not None:
            raise RuleError(f"policy {code} version {version_label} already exists")
        previous = conn.execute(
            "SELECT id FROM policies WHERE code = ? AND status = 'active' ORDER BY id DESC", (code,)
        ).fetchone()
        policy_id = helpers.insert_fields(
            conn,
            "policies",
            code=code,
            title=title,
            category=category,
            version_label=version_label,
            owner_staff_id=owner_staff_id,
            summary=summary,
            supersedes_id=int(previous[0]) if previous else None,
        )
        helpers.audit(conn, actor, "policy.add", "policies", policy_id, f"{code} v{version_label}")
        return policy_detail(conn, policy_id)


def submit_policy(store: Store, actor: str, policy_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        policy = helpers.get_row(conn, "policies", policy_id)
        if policy["status"] != "draft":
            raise StateError(f"policy {policy_id} is {policy['status']}; cannot submit")
        if not policy["owner_staff_id"]:
            raise RuleError("policy needs a named owner before review")
        conn.execute(
            "UPDATE policies SET status = 'in_review', updated_at = ? WHERE id = ?",
            (helpers.now_iso(), policy_id),
        )
        helpers.audit(conn, actor, "policy.submit", "policies", policy_id, str(policy["code"]))
        return policy_detail(conn, policy_id)


def approve_policy(
    store: Store,
    actor: str,
    policy_id: int,
    *,
    approved_by_staff_id: int,
    effective_on: object = None,
    review_due_on: object = None,
    on: object = None,
) -> Record:
    """Approve an in-review policy; supersedes the active version of its code."""
    actor = helpers.require_actor(actor)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    effective = (
        validation.parse_date(effective_on, "effective_on") if effective_on is not None else day
    )
    if review_due_on is None:
        raise ValidationError("review_due_on is required when approving a policy")
    review_due = validation.parse_date(review_due_on, "review_due_on")
    if review_due <= effective:
        raise ValidationError("review_due_on must be after effective_on")
    with store.write() as conn:
        policy = helpers.get_row(conn, "policies", policy_id)
        if policy["status"] != "in_review":
            raise StateError(f"policy {policy_id} is {policy['status']}; cannot approve")
        approver = helpers.get_row(conn, "staff", approved_by_staff_id)
        if approver["role"] not in APPROVER_ROLES:
            raise RuleError("policy approver must be a supervisor or coordinator")
        if approved_by_staff_id == policy["owner_staff_id"]:
            raise RuleError("policy owner cannot approve their own policy")
        superseded = conn.execute(
            "SELECT id FROM policies WHERE code = ? AND status = 'active' AND id != ?",
            (policy["code"], policy_id),
        ).fetchall()
        for row in superseded:
            conn.execute(
                "UPDATE policies SET status = 'superseded', updated_at = ? WHERE id = ?",
                (helpers.now_iso(), int(row[0])),
            )
        helpers.update_fields(
            conn,
            "policies",
            policy_id,
            status="active",
            approved_by_staff_id=approved_by_staff_id,
            approved_on=day.isoformat(),
            effective_on=effective.isoformat(),
            review_due_on=review_due.isoformat(),
            supersedes_id=helpers.keep_none(int(superseded[0][0]) if superseded else None),
        )
        helpers.audit(
            conn,
            actor,
            "policy.approve",
            "policies",
            policy_id,
            f"{policy['code']} v{policy['version_label']}",
        )
        return policy_detail(conn, policy_id, as_of=day)


def retire_policy(
    store: Store, actor: str, policy_id: int, *, reason: str, on: object = None
) -> Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason", max_len=1000)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        policy = helpers.get_row(conn, "policies", policy_id)
        if policy["status"] not in ("draft", "in_review", "active"):
            raise StateError(f"policy {policy_id} is {policy['status']}; cannot retire")
        conn.execute(
            "UPDATE policies SET status = 'retired', retire_reason = ?, updated_at = ?"
            " WHERE id = ?",
            (reason, helpers.now_iso(), policy_id),
        )
        helpers.audit(conn, actor, "policy.retire", "policies", policy_id, reason[:120])
        return policy_detail(conn, policy_id, as_of=day)


def record_review(
    store: Store, actor: str, policy_id: int, *, review_due_on: object, on: object = None
) -> Record:
    """Record a completed review of an active policy, setting the next due date."""
    actor = helpers.require_actor(actor)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    review_due = validation.parse_date(review_due_on, "review_due_on")
    if review_due <= day:
        raise ValidationError("next review_due_on must be after the review date")
    with store.write() as conn:
        policy = helpers.get_row(conn, "policies", policy_id)
        if policy["status"] != "active":
            raise StateError(f"policy {policy_id} is {policy['status']}; cannot review")
        conn.execute(
            "UPDATE policies SET review_due_on = ?, updated_at = ? WHERE id = ?",
            (review_due.isoformat(), helpers.now_iso(), policy_id),
        )
        helpers.audit(
            conn, actor, "policy.review", "policies", policy_id, f"next={review_due.isoformat()}"
        )
        return policy_detail(conn, policy_id, as_of=day)


def acknowledge_policy(
    store: Store, actor: str, policy_id: int, *, staff_id: int, on: object = None
) -> Record:
    actor = helpers.require_actor(actor)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        policy = helpers.get_row(conn, "policies", policy_id)
        if policy["status"] != "active":
            raise StateError(
                f"policy {policy_id} is {policy['status']}; only active policies"
                " collect acknowledgements"
            )
        staff = helpers.get_row(conn, "staff", staff_id)
        if not staff["active"]:
            raise RuleError(f"staff {staff_id} is inactive")
        if policy["effective_on"] and day < date.fromisoformat(str(policy["effective_on"])):
            raise RuleError("cannot acknowledge a policy before its effective date")
        existing = conn.execute(
            "SELECT id FROM policy_acknowledgements WHERE policy_id = ? AND staff_id = ?",
            (policy_id, staff_id),
        ).fetchone()
        if existing is not None:
            raise RuleError(f"staff {staff_id} has already acknowledged policy {policy_id}")
        cur = conn.execute(
            "INSERT INTO policy_acknowledgements (policy_id, staff_id, acknowledged_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (policy_id, staff_id, day.isoformat(), helpers.now_iso(), helpers.now_iso()),
        )
        helpers.audit(
            conn,
            actor,
            "policy.acknowledge",
            "policies",
            policy_id,
            f"staff={staff_id} ack={helpers.last_id(cur)}",
        )
        return policy_detail(conn, policy_id, as_of=day)


list_policies = listing.detail_lister(
    "policies|code, id|status:str? category:str? as_of:object",
    policy_detail,
    ("day;choice:status;choice:category", POLICY_STATUSES, POLICY_CATEGORIES),
)


def _policies_report_body(store: Store, day: date) -> Record:
    policies = list_policies(store, as_of=day)
    active = [p for p in policies if p["status"] == "active"]
    overdue = [p for p in active if p["review_overdue"]]
    due_soon = [p for p in active if p["review_due_soon"]]
    low_ack = [
        p
        for p in active
        if p["acknowledgement_pct"] is not None and float(p["acknowledgement_pct"]) < 100.0
    ]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "policies": len(policies),
            "active": len(active),
            "draft": sum(1 for p in policies if p["status"] == "draft"),
            "in_review": sum(1 for p in policies if p["status"] == "in_review"),
            "review_overdue": len(overdue),
            "review_due_30d": len(due_soon),
            "active_with_outstanding_acknowledgements": len(low_ack),
        },
        "review_overdue": overdue,
        "review_due_soon": due_soon,
        "outstanding_acknowledgements": [
            helpers.project(p, "policy_id=id code acknowledgement_pct outstanding_staff_ids")
            for p in low_ack
        ],
        "active_policies": active,
    }


policies_report = listing.report_maker(_policies_report_body)
