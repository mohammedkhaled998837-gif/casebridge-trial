"""Volunteer checks, recruitment events and the funnel report.

Checks are the safeguarding front door: a reference or identity
check is requested, received, then verified by a named staff
member, and verified checks can expire. The report joins campaign
funnels, stale applications, overdue/expiring checks, interview
no-shows and source effectiveness so coordinators see where
recruitment is actually leaking.
"""

import statistics
from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError
from .recruitment import CHECK_KINDS, list_applications, list_campaigns
from .store import Store

CHECK_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "requested": ("received", "failed"),
    "received": ("verified", "failed"),
    "verified": (),
    "failed": (),
    "expired": (),
}


def request_check(
    store: Store,
    actor: str,
    *,
    volunteer_id: int,
    kind: str = "reference",
    requested_on: object = None,
    due_on: object = None,
    reference: str = "",
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", CHECK_KINDS)
    day = (
        validation.parse_date(requested_on, "requested_on")
        if requested_on is not None
        else date.today()
    )
    due = (
        validation.parse_date(due_on, "due_on") if due_on is not None else day + timedelta(days=21)
    )
    helpers.require_order(due, day, "due_on cannot be before requested_on", error=RuleError)
    reference = validation.optional_text(reference, "reference")
    with store.write() as conn:
        helpers.get_row(conn, "volunteers", volunteer_id)
        open_check = conn.execute(
            "SELECT id FROM volunteer_checks WHERE volunteer_id = ? AND kind = ?"
            " AND status IN ('requested', 'received')",
            (volunteer_id, kind),
        ).fetchone()
        if open_check:
            raise RuleError(
                f"volunteer {volunteer_id} already has an open {kind} check ({open_check['id']})"
            )
        check_id = helpers.insert_fields(
            conn,
            "volunteer_checks",
            "volunteer_id kind requested_on due_on reference",
            (volunteer_id, kind, day.isoformat(), due.isoformat(), reference),
        )
        helpers.audit(conn, actor, "recruitment.check_request", "volunteer_checks", check_id, kind)
        return helpers.row_dict(helpers.get_row(conn, "volunteer_checks", check_id))


def transition_check(
    store: Store,
    actor: str,
    check_id: int,
    *,
    to_status: str,
    on: object = None,
    verified_by_staff_id: int | None = None,
    expires_on: object = None,
) -> entries.Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", ("received", "verified", "failed")
    )
    day = validation.parse_date(on, "on") if on is not None else date.today()
    expires = validation.parse_date(expires_on, "expires_on") if expires_on is not None else None
    with store.write() as conn:
        check = helpers.get_row(conn, "volunteer_checks", check_id)
        if to_status not in CHECK_TRANSITIONS[str(check["status"])]:
            raise StateError(f"check {check_id} cannot move {check['status']} -> {to_status}")
        received = check["received_on"]
        verifier = check["verified_by_staff_id"]
        expiry = check["expires_on"]
        if to_status == "received":
            if day.isoformat() < check["requested_on"]:
                raise RuleError("received_on cannot predate the request")
            received = day.isoformat()
        if to_status == "verified":
            if verified_by_staff_id is None:
                raise RuleError("verifying a check requires a named staff verifier")
            staff = helpers.get_row(conn, "staff", verified_by_staff_id)
            if not staff["active"]:
                raise RuleError(f"verifier {verified_by_staff_id} is inactive")
            verifier = verified_by_staff_id
            if expires is not None:
                helpers.require_order(
                    expires,
                    received,
                    "expires_on must be after the received date",
                    strict=True,
                    error=RuleError,
                )
                expiry = expires.isoformat()
        helpers.update_fields(
            conn,
            "volunteer_checks",
            check_id,
            "status received_on verified_by_staff_id expires_on",
            (to_status, received, verifier, expiry),
        )
        helpers.audit(
            conn, actor, "recruitment.check_transition", "volunteer_checks", check_id, to_status
        )
        return helpers.row_dict(helpers.get_row(conn, "volunteer_checks", check_id))


def expire_checks(store: Store, actor: str, *, as_of: object = None) -> entries.Record:
    """Sweep verified checks past their expiry into 'expired'."""
    actor, day = helpers.actor_day(actor, as_of, "as_of")
    with store.write() as conn:
        rows = conn.execute(
            "SELECT id FROM volunteer_checks WHERE status = 'verified'"
            " AND expires_on IS NOT NULL AND expires_on < ?",
            (day.isoformat(),),
        ).fetchall()
        for row in rows:
            helpers.update_fields(conn, "volunteer_checks", row["id"], "status", ("expired",))
            helpers.audit(
                conn, actor, "recruitment.check_expire", "volunteer_checks", int(row["id"])
            )
        return {"expired": len(rows), "as_of": day.isoformat()}


def list_checks(
    store: Store,
    *,
    volunteer_id: int | None = None,
    status: entries.OptText = None,
    as_of: object = None,
) -> list[entries.Record]:
    checks = listing.row_list(
        store,
        "volunteer_checks c JOIN volunteers v ON v.id = c.volunteer_id|c.due_on, c.id",
        "c.*, v.full_name AS volunteer_name",
        (
            ("day", as_of),
            ("parent", "c.volunteer_id", volunteer_id, "volunteers"),
            ("choice", "c.status", status, tuple(CHECK_TRANSITIONS), "status"),
        ),
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    for check in checks:
        check["overdue"] = bool(
            check["status"] in ("requested", "received")
            and check["due_on"]
            and check["due_on"] < day.isoformat()
        )
        check["current"] = bool(
            check["status"] == "verified"
            and (not check["expires_on"] or check["expires_on"] >= day.isoformat())
        )
    return checks


def create_event(
    store: Store,
    actor: str,
    *,
    title: str,
    held_on: object,
    campaign_id: int | None = None,
    venue: str = "",
    capacity: int = 0,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    day = validation.parse_date(held_on, "held_on")
    venue = validation.optional_text(venue, "venue")
    capacity = validation.require_int(capacity, "capacity", minimum=0, maximum=100000)
    with store.write() as conn:
        helpers.check_ref(conn, "recruitment_campaigns", campaign_id)
        event_id = helpers.insert_fields(
            conn,
            "recruitment_events",
            "campaign_id title held_on venue capacity",
            (campaign_id, title, day.isoformat(), venue, capacity),
        )
        helpers.audit(
            conn, actor, "recruitment.event_create", "recruitment_events", event_id, title
        )
        return helpers.row_dict(helpers.get_row(conn, "recruitment_events", event_id))


def complete_event(
    store: Store, actor: str, event_id: int, *, registrations: int, attendees: int
) -> entries.Record:
    actor, registrations = helpers.actor_int(actor, registrations, "registrations", 0, 100000)
    attendees = validation.require_int(attendees, "attendees", minimum=0, maximum=100000)
    with store.write() as conn:
        event = helpers.get_row(conn, "recruitment_events", event_id)
        if event["status"] != "planned":
            raise StateError(f"event {event_id} is already {event['status']}")
        if event["capacity"] and attendees > event["capacity"]:
            raise RuleError(f"attendees {attendees} exceed venue capacity {event['capacity']}")
        helpers.update_fields(
            conn,
            "recruitment_events",
            event_id,
            "status registrations attendees",
            ("held", registrations, attendees),
        )
        helpers.audit(conn, actor, "recruitment.event_complete", "recruitment_events", event_id)
        result = helpers.row_dict(helpers.get_row(conn, "recruitment_events", event_id))
        result["attendance_rate_pct"] = (
            round(100 * attendees / registrations, 1) if registrations else None
        )
        return result


def cancel_event(store: Store, actor: str, event_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        event = helpers.get_row(conn, "recruitment_events", event_id)
        if event["status"] != "planned":
            raise StateError(f"event {event_id} is already {event['status']}")
        helpers.update_fields(conn, "recruitment_events", event_id, "status", ("cancelled",))
        helpers.audit(conn, actor, "recruitment.event_cancel", "recruitment_events", event_id)
        return helpers.row_dict(helpers.get_row(conn, "recruitment_events", event_id))


list_events = listing.row_lister(
    "recruitment_events|held_on, id|campaign_id:int? status:str?",
    "*",
    ("parent:campaign_id:recruitment_campaigns;choice:status", ("planned", "held", "cancelled")),
)


def recruitment_report(
    store: Store, *, as_of: object = None, stale_target_days: int | None
) -> entries.Record:
    """Funnel report; stale is judged only by the clinic's own target.

    ``stale_target_days`` must be passed explicitly: a number is the
    clinic's choice, and None means stale is not assessed. The
    program invents no target of its own.
    """
    if stale_target_days is not None:
        stale_target_days = validation.require_int(
            stale_target_days, "stale_target_days", minimum=0, maximum=3650
        )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    campaigns = list_campaigns(store)
    applications = list_applications(store, as_of=day, stale_target_days=stale_target_days)
    checks = list_checks(store, as_of=day)
    interviews = helpers.select_rows(store.conn, "volunteer_interviews")
    events = list_events(store)
    by_stage = helpers.group_entries(applications, "stage")
    decided = by_stage.get("accepted", 0) + by_stage.get("rejected", 0)
    accepted_days = [
        (
            date.fromisoformat(str(a["stage_changed_on"]))
            - date.fromisoformat(str(a["applied_on"]))
        ).days
        for a in applications
        if a["stage"] == "accepted"
    ]
    sources: dict[str, dict[str, int]] = {}
    for app in applications:
        source = str(app["source"] or "unspecified")
        bucket = sources.setdefault(source, {"applications": 0, "accepted": 0})
        bucket["applications"] += 1
        if app["stage"] == "accepted":
            bucket["accepted"] += 1
    held_events = entries.select(events, "status=held")
    completed = entries.select(interviews, "status=completed")
    no_shows = entries.select(interviews, "status=no_show")
    return {
        "as_of": day.isoformat(),
        "stale_target_days": stale_target_days,
        "campaigns": campaigns,
        "funnel_by_stage": by_stage,
        "conversion_pct": (
            round(100 * by_stage.get("accepted", 0) / len(applications), 1)
            if applications
            else None
        ),
        "acceptance_of_decided_pct": (
            round(100 * by_stage.get("accepted", 0) / decided, 1) if decided else None
        ),
        "median_days_to_acceptance": (statistics.median(accepted_days) if accepted_days else None),
        "stale_applications": entries.select(applications, "stale"),
        "overdue_checks": entries.select(checks, "overdue"),
        "checks_expiring_60d": [
            c
            for c in checks
            if c["current"]
            and c["expires_on"]
            and day.isoformat() <= c["expires_on"] <= (day + timedelta(days=60)).isoformat()
        ],
        "interviews": {
            "scheduled": entries.count(interviews, "status=scheduled"),
            "completed": len(completed),
            "no_shows": len(no_shows),
            "no_show_rate_pct": (
                round(100 * len(no_shows) / (len(completed) + len(no_shows)), 1)
                if completed or no_shows
                else None
            ),
        },
        "events": {
            "held": len(held_events),
            "registrations": entries.total(held_events, "registrations"),
            "attendees": entries.total(held_events, "attendees"),
        },
        "source_effectiveness": sources,
    }
