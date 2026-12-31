"""IT systems register, licence seats and access reviews.

Operations only. This records which systems the clinic uses, who owns
each one, how many licence seats it holds, and which staff hold
access at what level. Periodic access reviews snapshot the live
grants; completing a review applies its revoke decisions. Passwords,
tokens and other secrets are never stored here. Retiring a system
requires every grant to be revoked first, so access cannot outlive
the system record.
"""

from datetime import date, timedelta

from . import entries, helpers, history, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

SYSTEM_CATEGORIES = tuple(
    "case_management email finance hr storage communications website other".split()
)
SYSTEM_STATUSES = ("active", "retiring", "retired")
CRITICALITIES = ("standard", "important", "critical")
ACCESS_LEVELS = ("read_only", "standard", "admin")
GRANT_STATUSES = ("active", "revoked", "expired")
REVIEW_STATUSES = validation.COMPLETION_STATUSES
REVIEW_DECISIONS = ("pending", "keep", "revoke")
ADMIN_APPROVER_ROLES = validation.LEAD_ROLES


def _renewal_window(value: int | None) -> int | None:
    if value is None:
        return None
    return validation.require_int(value, "renewal_window_days", minimum=0, maximum=3650)


def system_detail(
    conn: entries.Conn,
    system_id: int,
    *,
    as_of: date | None = None,
    renewal_window_days: int | None = None,
) -> entries.Record:
    system = helpers.fetch_dict(conn, "it_systems", system_id)
    day = as_of or date.today()
    history.restore(conn, "it_systems", system, day)
    grants = helpers.query_dicts(
        conn,
        "SELECT g.*, s.name AS staff_name, s.active AS staff_active"
        " FROM system_access_grants g JOIN staff s ON s.id = g.staff_id"
        " WHERE g.system_id = ? ORDER BY g.status, g.id",
        (system_id,),
    )
    grants = [g for g in grants if g["granted_on"] <= day.isoformat()]
    for grant in grants:
        _present_grant(grant, day)
    system["grants"] = grants
    active = helpers.matching(grants, "status", "active")
    system["active_grants"] = len(active)
    system["admin_grants"] = entries.count(active, "access_level=admin")
    system["inactive_staff_grants"] = entries.count(active, "!staff_active")
    seats = int(system["licence_seats"])
    system["seats_free"] = seats - len(active) if seats else None
    system["over_seats"] = bool(seats and len(active) > seats)
    renewal = system["licence_renewal_on"]
    window = _renewal_window(renewal_window_days)
    # Due-soon is judged only by the clinic's own window; omitted, it
    # is not assessed (None) instead of judged against an invented
    # 45 days. Overdue below is a fact and needs no window.
    system["renewal_due"] = (
        None
        if window is None
        else bool(
            system["status"] == "active"
            and renewal is not None
            and day <= date.fromisoformat(str(renewal)) <= day + timedelta(days=window)
        )
    )
    system["renewal_overdue"] = bool(
        system["status"] == "active"
        and renewal is not None
        and date.fromisoformat(str(renewal)) < day
    )
    interval = int(system["review_interval_days"])
    last = system["last_review_on"]
    system["next_review_due_on"] = (
        (date.fromisoformat(str(last)) + timedelta(days=interval)).isoformat() if last else None
    )
    system["review_overdue"] = bool(
        system["status"] == "active"
        and (last is None or date.fromisoformat(str(system["next_review_due_on"])) < day)
    )
    system["open_reviews"] = helpers.row_count(
        conn, "access_reviews WHERE system_id = ? AND status = 'open'", (system_id,)
    )
    return system


def add_system(
    store: Store,
    actor: str,
    *,
    name: str,
    vendor: str = "",
    category: str = "other",
    owner_staff_id: int | None = None,
    criticality: str = "standard",
    licence_seats: int = 0,
    licence_renewal_on: object = None,
    annual_cost_cents: int = 0,
    review_interval_days: int = 90,
    note: str = "",
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    vendor = validation.optional_text(vendor, "vendor", max_len=200)
    category = validation.require_choice(category, "category", SYSTEM_CATEGORIES)
    criticality, licence_seats = helpers.choice_int(
        criticality, "criticality", CRITICALITIES, licence_seats, "licence_seats", 0, 100_000
    )
    renewal = validation.optional_date(licence_renewal_on, "licence_renewal_on")
    annual_cost_cents = validation.require_int(
        annual_cost_cents, "annual_cost_cents", 0, 1_000_000_000
    )
    review_interval_days = validation.require_int(
        review_interval_days, "review_interval_days", 7, 730
    )
    note = validation.optional_text(note, "note")
    if criticality == "critical" and owner_staff_id is None:
        raise ValidationError("a critical system needs a named owner")
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        key = validation.normalize_name(name)
        if helpers.first_row(conn, "SELECT id FROM it_systems WHERE name_key = ?", (key,)):
            raise RuleError(f"a system matching '{name}' is already registered")
        system_id = helpers.insert_audited(
            conn,
            actor,
            "it_systems",
            "it_access.system.add",
            name=name,
            name_key=key,
            vendor=vendor,
            category=category,
            owner_staff_id=owner_staff_id,
            criticality=criticality,
            licence_seats=licence_seats,
            licence_renewal_on=renewal.isoformat() if renewal else None,
            annual_cost_cents=annual_cost_cents,
            review_interval_days=review_interval_days,
            note=note,
            audit_detail=category,
        )
        return system_detail(conn, system_id)


def transition_system(
    store: Store, actor: str, system_id: int, *, to_status: str, on: object = None, note: str = ""
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("retiring", "retired", "active"), on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    allowed = {"retiring": ("active",), "retired": ("active", "retiring"), "active": ("retiring",)}
    with store.write() as conn:
        system = helpers.get_row(conn, "it_systems", system_id)
        if system["status"] not in allowed[to_status]:
            raise StateError(
                f"system {system_id} is {system['status']}; cannot move to {to_status}"
            )
        if to_status == "retired":
            live = helpers.row_count(
                conn, "system_access_grants WHERE system_id = ? AND status = 'active'", (system_id,)
            )
            if live:
                raise RuleError(f"{live} active access grant(s) block retiring this system")
            open_reviews = helpers.row_count(
                conn, "access_reviews WHERE system_id = ? AND status = 'open'", (system_id,)
            )
            if open_reviews:
                raise RuleError(f"{open_reviews} open access review(s) block retirement")
        history.remember(conn, "it_systems", system, day)
        conn.execute(
            "UPDATE it_systems SET status = ?,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (to_status, note, note, helpers.now_iso(), system_id),
        )
        helpers.audit(conn, actor, f"it_access.system.{to_status}", "it_systems", system_id, "")
        return system_detail(conn, system_id, as_of=day)


def renew_licence(
    store: Store,
    actor: str,
    system_id: int,
    *,
    licence_renewal_on: object,
    licence_seats: int | None = None,
    annual_cost_cents: int | None = None,
) -> entries.Record:
    actor, renewal = helpers.actor_date(actor, licence_renewal_on, "licence_renewal_on")
    if licence_seats is not None:
        licence_seats = validation.require_int(
            licence_seats, "licence_seats", minimum=0, maximum=100_000
        )
    if annual_cost_cents is not None:
        annual_cost_cents = validation.require_int(
            annual_cost_cents, "annual_cost_cents", 0, 1_000_000_000
        )
    with store.write() as conn:
        system = helpers.get_row(conn, "it_systems", system_id)
        if system["status"] == "retired":
            raise StateError(f"system {system_id} is retired; cannot renew its licence")
        if system["licence_renewal_on"] and renewal <= date.fromisoformat(
            str(system["licence_renewal_on"])
        ):
            raise ValidationError("the new renewal date must be after the current one")
        active = helpers.row_count(
            conn, "system_access_grants WHERE system_id = ? AND status = 'active'", (system_id,)
        )
        if licence_seats is not None and 0 < licence_seats < active:
            raise RuleError(
                f"{active} active grants exceed the proposed {licence_seats} licence seats"
            )
        history.remember(conn, "it_systems", system)
        conn.execute(
            "UPDATE it_systems SET licence_renewal_on = ?,"
            " licence_seats = COALESCE(?, licence_seats),"
            " annual_cost_cents = COALESCE(?, annual_cost_cents), updated_at = ? WHERE id = ?",
            (renewal.isoformat(), licence_seats, annual_cost_cents, helpers.now_iso(), system_id),
        )
        return audited(
            conn,
            actor,
            "it_access.system.renew",
            "it_systems",
            system_id,
            system_detail,
            renewal.isoformat(),
        )


# IT systems; renewal due-soon judged only by the clinic's window
# (``renewal_window_days`` omitted means it is not assessed).
list_systems = listing.detail_lister(
    "it_systems|name, id|status:str? category:str? as_of:object renewal_window_days:int?",
    system_detail,
    ("day;choice:status;choice:category", SYSTEM_STATUSES, SYSTEM_CATEGORIES),
    detail_kwargs=lambda values: {
        "renewal_window_days": _renewal_window(values["renewal_window_days"])
    },
)


def _present_grant(grant: entries.Record, day: date) -> None:
    if grant["revoked_on"] and grant["revoked_on"] > day.isoformat():
        grant.update(status="active", revoked_on=None, revoke_reason="")


def grant_detail(conn: entries.Conn, grant_id: int, *, as_of: date | None = None) -> entries.Record:
    grant = helpers.fetch_dict(conn, "system_access_grants", grant_id)
    day = as_of or date.today()
    _present_grant(grant, day)
    system = helpers.get_row(conn, "it_systems", int(grant["system_id"]))
    staff = helpers.get_row(conn, "staff", int(grant["staff_id"]))
    grant["system_name"] = str(system["name"])
    grant["staff_name"] = str(staff["name"])
    grant["staff_active"] = bool(staff["active"])
    grant["expiry_overdue"] = bool(
        grant["status"] == "active"
        and grant["expires_on"] is not None
        and date.fromisoformat(str(grant["expires_on"])) < day
    )
    grant["expiring_soon"] = bool(
        grant["status"] == "active"
        and grant["expires_on"] is not None
        and day <= date.fromisoformat(str(grant["expires_on"])) <= day + timedelta(days=14)
    )
    return grant


def grant_access(
    store: Store,
    actor: str,
    *,
    system_id: int,
    staff_id: int,
    access_level: str = "standard",
    granted_on: object = None,
    granted_by_staff_id: int | None = None,
    expires_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, access_level, granted = helpers.choice_day_inputs(
        actor, access_level, ACCESS_LEVELS, granted_on, "access_level/granted_on"
    )
    validation.require_not_future(granted, "granted_on")
    expires = validation.optional_date(expires_on, "expires_on")
    if expires is not None and expires <= granted:
        raise ValidationError("expires_on must be after granted_on")
    note = validation.optional_text(note, "note")
    if access_level == "admin" and granted_by_staff_id is None:
        raise ValidationError("admin access needs a named grantor")
    with store.write() as conn:
        system = helpers.get_row(conn, "it_systems", system_id)
        if system["status"] != "active":
            raise StateError(f"system {system_id} is {system['status']}; cannot grant access")
        helpers.active_staff(conn, staff_id)
        if granted_by_staff_id is not None:
            grantor = helpers.active_staff(conn, granted_by_staff_id)
            if granted_by_staff_id == staff_id:
                raise RuleError("access cannot be granted by the staff member themselves")
            if access_level == "admin" and grantor["role"] not in ADMIN_APPROVER_ROLES:
                raise RuleError("admin access must be granted by a supervisor or coordinator")
        if helpers.first_row(
            conn,
            "SELECT id FROM system_access_grants"
            " WHERE system_id = ? AND staff_id = ? AND status = 'active'",
            (system_id, staff_id),
        ):
            raise RuleError("that staff member already holds active access to this system")
        seats = int(system["licence_seats"])
        if seats:
            active = helpers.row_count(
                conn, "system_access_grants WHERE system_id = ? AND status = 'active'", (system_id,)
            )
            if active >= seats:
                raise RuleError(f"all {seats} licence seats for this system are in use")
        grant_id = helpers.insert_audited(
            conn,
            actor,
            "system_access_grants",
            "it_access.grant",
            system_id=system_id,
            staff_id=staff_id,
            access_level=access_level,
            granted_on=granted.isoformat(),
            granted_by_staff_id=granted_by_staff_id,
            expires_on=expires.isoformat() if expires else None,
            note=note,
            audit_detail=access_level,
        )
        return grant_detail(conn, grant_id, as_of=granted)


def revoke_access(
    store: Store, actor: str, grant_id: int, *, reason: str, on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        grant = helpers.get_row(conn, "system_access_grants", grant_id)
        if grant["status"] != "active":
            raise StateError(f"access grant {grant_id} is {grant['status']}; cannot revoke it")
        if day < date.fromisoformat(str(grant["granted_on"])):
            raise ValidationError("revocation date cannot precede the grant date")
        helpers.update_fields(
            conn,
            "system_access_grants",
            grant_id,
            "status revoked_on revoke_reason",
            ("revoked", day.isoformat(), reason),
        )
        helpers.audit(conn, actor, "it_access.revoke", "system_access_grants", grant_id, "")
        return grant_detail(conn, grant_id, as_of=day)


def expire_grants(store: Store, actor: str, *, as_of: object = None) -> entries.Record:
    """Mark active grants past their expiry date as expired (idempotent)."""
    actor, day = helpers.actor_day(actor, as_of, "as_of")
    validation.require_not_future(day, "as_of")
    with store.write() as conn:
        rows = conn.execute(
            "SELECT id FROM system_access_grants WHERE status = 'active'"
            " AND expires_on IS NOT NULL AND expires_on < ? ORDER BY id",
            (day.isoformat(),),
        ).fetchall()
        for row in rows:
            helpers.update_fields(
                conn,
                "system_access_grants",
                int(row["id"]),
                "status revoked_on revoke_reason",
                ("expired", day.isoformat(), "expiry date passed"),
            )
            helpers.audit(
                conn, actor, "it_access.expire", "system_access_grants", int(row["id"]), ""
            )
        return {"as_of": day.isoformat(), "expired": len(rows)}


list_grants = listing.detail_lister(
    "system_access_grants|granted_on, id|system_id:int? staff_id:int? status:str? as_of:object",
    grant_detail,
    (
        ("day", "as_of"),
        ("eq", "system_id", "system_id"),
        ("eq", "staff_id", "staff_id"),
        ("choice", "status", "status", GRANT_STATUSES),
    ),
)


from .it_reviews import (  # noqa: E402
    create_review as create_review,
    decide_review_item as decide_review_item,
    deprovision_staff as deprovision_staff,
    it_access_report as it_access_report,
    list_reviews as list_reviews,
    resolve_review as resolve_review,
    review_detail as review_detail,
)
