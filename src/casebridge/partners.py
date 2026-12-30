"""Partner organisations and referral follow-up tracking.

Referrals used to be free-text organisation names. Partners give
that a roster: who the clinic refers to, which issue areas they
cover, a contact, and how quickly they are expected to respond.
Referrals can link to a partner (issue coverage is checked), and
each referral can carry follow-up tasks with due dates so nothing
sent out is forgotten. Response-time reporting compares the first
status change away from ``sent`` with the partner's target.
Operations only: this tracks hand-offs, it does not judge any
partner's advice or outcomes.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, OptText, Record, Row, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store


def _parse_issue_areas(value: object) -> StrList:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, list):
        parts = list(value)
    else:
        raise ValidationError("issue_areas must be a comma-separated list")
    areas = sorted(
        {validation.require_choice(p, "issue_area", validation.ISSUE_AREAS) for p in parts}
    )
    return areas


def partner_detail(conn: Conn, partner_id: int) -> Record:
    partner = helpers.row_dict(helpers.get_row(conn, "partners", partner_id))
    partner["issue_area_list"] = partner["issue_areas"].split(",") if partner["issue_areas"] else []
    partner["referrals_by_status"] = helpers.group_counts(
        conn, "status", "referrals WHERE partner_id = ?", (partner_id,)
    )
    partner["open_referrals"] = sum(
        partner["referrals_by_status"].get(status, 0) for status in ("sent", "accepted")
    )
    partner["pending_followups"] = helpers.row_count(
        conn,
        "referral_followups f JOIN referrals r ON r.id = f.referral_id"
        " WHERE r.partner_id = ? AND f.status = 'pending'",
        (partner_id,),
    )
    return partner


def add_partner(
    store: Store,
    actor: str,
    *,
    organisation: str,
    contact: str = "",
    issue_areas: object = "",
    response_target_days: int,
) -> Record:
    actor, organisation = helpers.actor_text(actor, organisation, "organisation")
    contact = validation.optional_text(contact, "contact", max_len=300)
    areas = _parse_issue_areas(issue_areas)
    response_target_days = validation.require_int(
        response_target_days, "response_target_days", 1, 365
    )
    with store.write() as conn:
        existing = conn.execute(
            "SELECT id, active FROM partners WHERE normalized_name = ?",
            (validation.normalize_name(organisation),),
        ).fetchone()
        if existing:
            state = "active" if existing["active"] else "inactive"
            raise RuleError(
                f"partner '{organisation}' already exists (id {existing['id']}, {state})"
            )
        cur = conn.execute(
            "INSERT INTO partners (organisation, normalized_name, contact, issue_areas,"
            " response_target_days, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                organisation,
                validation.normalize_name(organisation),
                contact,
                ",".join(areas),
                response_target_days,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        partner_id = helpers.last_id(cur)
        return audited(
            conn, actor, "partner.add", "partners", partner_id, partner_detail, organisation
        )


list_partners = listing.detail_lister(
    "partners|organisation, id|issue_area:str? include_inactive:bool=False",
    partner_detail,
    (
        ("unless", "active = 1", "include_inactive"),
        ("csv_choice", "issue_areas", "issue_area", validation.ISSUE_AREAS, "issue_area"),
    ),
)


def get_partner(store: Store, partner_id: int) -> Record:
    return partner_detail(store.conn, partner_id)


def deactivate_partner(store: Store, actor: str, partner_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        partner = helpers.get_row(conn, "partners", partner_id)
        if not partner["active"]:
            raise StateError(f"partner {partner_id} is already inactive")
        open_refs = conn.execute(
            "SELECT COUNT(*) FROM referrals WHERE partner_id = ?"
            " AND status IN ('sent', 'accepted')",
            (partner_id,),
        ).fetchone()[0]
        if open_refs:
            raise RuleError(
                f"partner {partner_id} has {open_refs} open referral(s);"
                " resolve them before deactivating"
            )
        conn.execute(
            "UPDATE partners SET active = 0, updated_at = ? WHERE id = ?",
            (helpers.now_iso(), partner_id),
        )
        return audited(conn, actor, "partner.deactivate", "partners", partner_id, partner_detail)


def check_partner_for_referral(conn: Conn, partner_id: int, issue_area: OptText) -> Row:
    """Validate a partner link for a new referral; return the row."""
    partner = helpers.get_row(conn, "partners", partner_id)
    if not partner["active"]:
        raise RuleError(f"partner {partner_id} is inactive")
    areas = partner["issue_areas"].split(",") if partner["issue_areas"] else []
    if areas and issue_area is not None and issue_area not in areas:
        raise RuleError(f"partner {partner_id} covers {', '.join(areas)}; referral is {issue_area}")
    return partner


# --- referral follow-ups --------------------------------------------


def add_followup(
    store: Store, actor: str, referral_id: int, *, due_on: object, note: str = ""
) -> Record:
    actor, due = helpers.actor_date(actor, due_on, "due_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        referral = helpers.get_row(conn, "referrals", referral_id)
        if referral["status"] in ("declined", "completed"):
            raise StateError(f"referral {referral_id} is {referral['status']}; no follow-up needed")
        helpers.require_order(
            due, referral["sent_on"], "due_on cannot be before the referral sent_on"
        )
        cur = conn.execute(
            "INSERT INTO referral_followups (referral_id, due_on, note, created_at)"
            " VALUES (?, ?, ?, ?)",
            (referral_id, due.isoformat(), note, helpers.now_iso()),
        )
        followup_id = helpers.last_id(cur)
        helpers.audit(
            conn, actor, "referral.followup_add", "referrals", referral_id, due.isoformat()
        )
        return helpers.row_dict(helpers.get_row(conn, "referral_followups", followup_id))


def complete_followup(
    store: Store,
    actor: str,
    followup_id: int,
    *,
    completed_on: object,
    outcome: str,
    next_due_on: object = None,
) -> Record:
    """Complete a follow-up, optionally chaining the next one."""
    actor, completed = helpers.actor_date(actor, completed_on, "completed_on")
    outcome = validation.require_text(outcome, "outcome", max_len=1000)
    next_due = (
        validation.parse_date(next_due_on, "next_due_on") if next_due_on is not None else None
    )
    helpers.require_order(next_due, completed, "next_due_on cannot be before completed_on")
    with store.write() as conn:
        followup = helpers.get_row(conn, "referral_followups", followup_id)
        if followup["status"] != "pending":
            raise StateError(f"follow-up {followup_id} is already {followup['status']}")
        conn.execute(
            "UPDATE referral_followups SET status = 'done', completed_on = ?, outcome = ?"
            " WHERE id = ?",
            (completed.isoformat(), outcome, followup_id),
        )
        helpers.audit(
            conn,
            actor,
            "referral.followup_complete",
            "referrals",
            int(followup["referral_id"]),
            outcome,
        )
        result = helpers.row_dict(helpers.get_row(conn, "referral_followups", followup_id))
        result["next_followup"] = None
        if next_due is not None:
            referral = helpers.get_row(conn, "referrals", int(followup["referral_id"]))
            if referral["status"] in ("sent", "accepted"):
                cur = conn.execute(
                    "INSERT INTO referral_followups (referral_id, due_on, note, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (followup["referral_id"], next_due.isoformat(), "", helpers.now_iso()),
                )
                result["next_followup"] = helpers.row_dict(
                    helpers.get_row(conn, "referral_followups", helpers.last_id(cur))
                )
        return result


def list_followups(
    store: Store, *, status: OptText = None, due_before: object = None, today: object = None
) -> list[Record]:
    rows = listing.row_list(
        store,
        "referral_followups f JOIN referrals r ON r.id = f.referral_id|f.due_on, f.id",
        "f.*, r.organisation, r.status AS referral_status, r.partner_id",
        (
            ("day", today, "today"),
            ("choice", "f.status", status, ("pending", "done"), "status"),
            ("clause_date", "f.due_on <= ?", due_before, "due_before"),
        ),
    )
    day = validation.parse_date(today, "today") if today is not None else date.today()
    for row in rows:
        row["days_until_due"] = (date.fromisoformat(row["due_on"]) - day).days
        row["overdue"] = row["status"] == "pending" and row["days_until_due"] < 0
    return rows


def partner_report(store: Store, *, today: object = None) -> list[Record]:
    """Per-partner referral volumes, aging and follow-up posture."""
    day = validation.parse_date(today, "today") if today is not None else date.today()
    result = []
    for partner in list_partners(store, include_inactive=True):
        open_rows = store.conn.execute(
            "SELECT sent_on FROM referrals WHERE partner_id = ? AND status IN ('sent', 'accepted')",
            (partner["id"],),
        ).fetchall()
        ages = [(day - date.fromisoformat(r["sent_on"])).days for r in open_rows]
        overdue_followups = int(
            store.conn.execute(
                "SELECT COUNT(*) FROM referral_followups f"
                " JOIN referrals r ON r.id = f.referral_id"
                " WHERE r.partner_id = ? AND f.status = 'pending' AND f.due_on < ?",
                (partner["id"], day.isoformat()),
            ).fetchone()[0]
        )
        result.append(
            {
                "partner_id": partner["id"],
                "organisation": partner["organisation"],
                "active": bool(partner["active"]),
                "issue_areas": partner["issue_area_list"],
                "response_target_days": partner["response_target_days"],
                "referrals_by_status": partner["referrals_by_status"],
                "open_referrals": partner["open_referrals"],
                "oldest_open_days": max(ages) if ages else None,
                "open_beyond_target": sum(
                    1 for age in ages if age > partner["response_target_days"]
                ),
                "pending_followups": partner["pending_followups"],
                "overdue_followups": overdue_followups,
            }
        )
    return result


def update_partner(
    store: Store,
    actor: str,
    partner_id: int,
    *,
    contact: OptText = None,
    issue_areas: object = None,
    response_target_days: int | None = None,
) -> Record:
    """Update contact, coverage or response target for a partner."""
    actor = helpers.require_actor(actor)
    if contact is None and issue_areas is None and response_target_days is None:
        raise ValidationError("nothing to update: pass contact, issue_areas or target days")
    with store.write() as conn:
        partner = helpers.get_row(conn, "partners", partner_id)
        if not partner["active"]:
            raise StateError(f"partner {partner_id} is inactive")
        new_contact = (
            validation.optional_text(contact, "contact", max_len=300)
            if contact is not None
            else partner["contact"]
        )
        new_areas = (
            ",".join(_parse_issue_areas(issue_areas))
            if issue_areas is not None
            else partner["issue_areas"]
        )
        new_target = (
            validation.require_int(
                response_target_days, "response_target_days", minimum=1, maximum=365
            )
            if response_target_days is not None
            else partner["response_target_days"]
        )
        conn.execute(
            "UPDATE partners SET contact = ?, issue_areas = ?, response_target_days = ?,"
            " updated_at = ? WHERE id = ?",
            (new_contact, new_areas, new_target, helpers.now_iso(), partner_id),
        )
        return audited(conn, actor, "partner.update", "partners", partner_id, partner_detail)


def snooze_followup(
    store: Store, actor: str, followup_id: int, *, due_on: object, note: str = ""
) -> Record:
    """Move a pending follow-up to a later date, keeping the trail."""
    actor, due = helpers.actor_date(actor, due_on, "due_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        followup = helpers.get_row(conn, "referral_followups", followup_id)
        if followup["status"] != "pending":
            raise StateError(f"follow-up {followup_id} is already {followup['status']}")
        helpers.require_order(
            due,
            followup["due_on"],
            "snoozed due_on must be after the current due date",
            strict=True,
        )
        combined_note = followup["note"]
        if note:
            combined_note = f"{combined_note} | snoozed: {note}".strip(" |")
        conn.execute(
            "UPDATE referral_followups SET due_on = ?, note = ? WHERE id = ?",
            (due.isoformat(), combined_note, followup_id),
        )
        helpers.audit(
            conn,
            actor,
            "referral.followup_snooze",
            "referrals",
            int(followup["referral_id"]),
            due.isoformat(),
        )
        return helpers.row_dict(helpers.get_row(conn, "referral_followups", followup_id))
