"""Service-user involvement panels.

Panels record how people who use the clinic shape the service:
membership with consent and accessibility needs, quorate meetings
with attendance, recommendations the clinic must answer with an
owner and a due date, and expense claims so participation is not
limited to those who can afford to volunteer their time. Nothing
here touches a member's own case; a person link is optional and a
display name alone is enough to take part.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

PANEL_STATUSES = ("forming", "active", "paused", "closed")
PANEL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "forming": ("active", "paused", "closed"),
    "active": ("paused", "closed"),
    "paused": ("active", "closed"),
    "closed": (),
}
MEMBER_ROLES = ("member", "chair", "vice_chair")
MEMBER_STATUSES = ("invited", "active", "paused", "left")
MEETING_MODES = ("in_person", "phone", "video", "hybrid")
RECOMMENDATION_CATEGORIES = ("service", "policy", "accessibility", "communications", "other")
RECOMMENDATION_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("accepted", "rejected", "deferred"),
    "accepted": ("in_progress", "implemented", "deferred"),
    "in_progress": ("implemented", "deferred"),
    "deferred": ("accepted", "rejected"),
    "implemented": (),
    "rejected": (),
}
EXPENSE_KINDS = ("travel", "childcare", "carer", "meals", "accessibility", "other")


def _active_member_count(conn: entries.Conn, panel_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM panel_members WHERE panel_id = ? AND status = 'active'",
        (panel_id,),
    ).fetchone()
    return int(row["n"])


def panel_detail(conn: entries.Conn, panel_id: int) -> entries.Record:
    panel = helpers.row_dict(helpers.get_row(conn, "involvement_panels", panel_id))
    panel.update(
        active_members=_active_member_count(conn, panel_id),
        invited_members=int(
            conn.execute(
                "SELECT COUNT(*) AS n FROM panel_members WHERE panel_id = ? AND status = 'invited'",
                (panel_id,),
            ).fetchone()["n"]
        ),
    )
    last = helpers.must_row(
        conn,
        "SELECT MAX(held_on) AS d FROM panel_meetings WHERE panel_id = ? AND status = 'held'",
        (panel_id,),
    )["d"]
    panel["last_held_on"] = last
    return panel


def create_panel(
    store: Store,
    actor: str,
    *,
    name: str,
    focus: str = "other",
    facilitator_staff_id: int | None = None,
    cadence_days: int = 90,
    target_members: int = 8,
    accessibility_notes: str = "",
    starts_on: object = None,
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    focus = validation.require_choice(focus, "focus", (*validation.ISSUE_AREAS, "all_services"))
    cadence_days, target_members = helpers.int_pair(
        cadence_days, "cadence_days", 7, 365, target_members, "target_members", 1, 100
    )
    accessibility_notes = validation.optional_text(accessibility_notes, "accessibility_notes")
    starts = validation.parse_date(starts_on, "starts_on") if starts_on is not None else None
    with store.write() as conn:
        if facilitator_staff_id is not None:
            facilitator = helpers.get_row(conn, "staff", facilitator_staff_id)
            if not facilitator["active"]:
                raise RuleError(f"facilitator {facilitator_staff_id} is inactive")
        for row in conn.execute(
            "SELECT name FROM involvement_panels WHERE status != 'closed'"
        ).fetchall():
            if validation.normalize_name(str(row["name"])) == validation.normalize_name(name):
                raise RuleError(f"an open panel named '{name}' already exists")
        panel_id = int(
            helpers.insert_row(
                conn,
                actor,
                "involvement_panels",
                "panel.create",
                "name focus facilitator_staff_id cadence_days target_members "
                "accessibility_notes starts_on",
                (
                    name,
                    focus,
                    facilitator_staff_id,
                    cadence_days,
                    target_members,
                    accessibility_notes,
                    starts.isoformat() if starts else None,
                ),
                audit_detail=name,
            )["id"]
        )
        return panel_detail(conn, panel_id)


def transition_panel(
    store: Store, actor: str, panel_id: int, *, to_status: str, on: object = None
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, PANEL_STATUSES, on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        panel = helpers.get_row(conn, "involvement_panels", panel_id)
        if to_status not in PANEL_TRANSITIONS[str(panel["status"])]:
            raise StateError(f"panel {panel_id} cannot move {panel['status']} -> {to_status}")
        if to_status == "active":
            needed = min(3, int(panel["target_members"]))
            if _active_member_count(conn, panel_id) < needed:
                raise RuleError(
                    f"panel needs at least {needed} active members before it can be active"
                )
        if to_status == "closed":
            open_recs = int(
                conn.execute(
                    "SELECT COUNT(*) AS n FROM panel_recommendations WHERE panel_id = ?"
                    " AND status IN ('proposed', 'accepted', 'in_progress')",
                    (panel_id,),
                ).fetchone()["n"]
            )
            if open_recs:
                raise RuleError(
                    f"panel has {open_recs} unanswered recommendation(s); resolve before closing"
                )
            helpers.update_fields(
                conn, "involvement_panels", panel_id, status="closed", ends_on=day.isoformat()
            )
        else:
            helpers.update_fields(conn, "involvement_panels", panel_id, status=to_status)
        return audited(
            conn, actor, "panel.transition", "involvement_panels", panel_id, panel_detail, to_status
        )


list_panels = listing.detail_lister(
    "involvement_panels|name|status:str?", panel_detail, ("choice:status", PANEL_STATUSES)
)


def add_member(
    store: Store,
    actor: str,
    *,
    panel_id: int,
    display_name: str = "",
    person_id: int | None = None,
    role: str = "member",
    consent_to_contact: bool = False,
    accessibility_needs: str = "",
    expenses_eligible: bool = True,
) -> entries.Record:
    actor, role, accessibility_needs = helpers.actor_choice_note(
        actor, role, "role", MEMBER_ROLES, accessibility_needs, note_field="accessibility_needs"
    )
    with store.write() as conn:
        panel = helpers.get_row(conn, "involvement_panels", panel_id)
        if panel["status"] == "closed":
            raise StateError(f"panel {panel_id} is closed")
        if person_id is not None:
            person = helpers.get_row(conn, "persons", person_id)
            if not display_name.strip():
                display_name = str(person["full_name"])
        display_name = validation.require_text(display_name, "display_name")
        for row in conn.execute(
            "SELECT person_id, display_name FROM panel_members"
            " WHERE panel_id = ? AND status IN ('invited', 'active', 'paused')",
            (panel_id,),
        ).fetchall():
            same_person = person_id is not None and row["person_id"] == person_id
            same_name = validation.normalize_name(
                str(row["display_name"])
            ) == validation.normalize_name(display_name)
            if same_person or same_name:
                raise RuleError(f"'{display_name}' is already on panel {panel_id}")
        if role == "chair":
            chair = helpers.first_row(
                conn,
                "SELECT id FROM panel_members WHERE panel_id = ? AND role = 'chair'"
                " AND status IN ('invited', 'active', 'paused')",
                (panel_id,),
            )
            if chair:
                raise RuleError(f"panel {panel_id} already has a chair (member {chair['id']})")
        return helpers.insert_row(
            conn,
            actor,
            "panel_members",
            "panel.member_add",
            "panel_id person_id display_name role consent_to_contact "
            "accessibility_needs expenses_eligible",
            (
                panel_id,
                person_id,
                display_name,
                role,
                1 if consent_to_contact else 0,
                accessibility_needs,
                1 if expenses_eligible else 0,
            ),
            audit_detail=display_name,
        )


def transition_member(
    store: Store,
    actor: str,
    member_id: int,
    *,
    to_status: str,
    on: object = None,
    consent_to_contact: bool | None = None,
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, MEMBER_STATUSES, on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    allowed: dict[str, tuple[str, ...]] = {
        "invited": ("active", "left"),
        "active": ("paused", "left"),
        "paused": ("active", "left"),
        "left": ("invited",),
    }
    with store.write() as conn:
        member = helpers.get_row(conn, "panel_members", member_id)
        if to_status not in allowed[str(member["status"])]:
            raise StateError(f"member {member_id} cannot move {member['status']} -> {to_status}")
        consent = (
            consent_to_contact
            if consent_to_contact is not None
            else bool(member["consent_to_contact"])
        )
        if to_status == "active" and not consent:
            raise RuleError("member must consent to contact before becoming active")
        joined = member["joined_on"]
        if to_status == "active" and not joined:
            joined = day.isoformat()
        left = day.isoformat() if to_status == "left" else None
        return helpers.update_row(
            conn,
            actor,
            "panel_members",
            member_id,
            "panel.member_transition",
            "status joined_on left_on consent_to_contact",
            (to_status, joined, left, 1 if consent else 0),
            audit_detail=to_status,
        )


list_members = listing.row_lister(
    "panel_members|panel_id, display_name|panel_id:int? status:str?",
    "*",
    ("parent:panel_id:involvement_panels;choice:status", MEMBER_STATUSES),
)


def schedule_meeting(
    store: Store,
    actor: str,
    *,
    panel_id: int,
    scheduled_on: object,
    mode: str = "in_person",
    location: str = "",
    agenda: str = "",
) -> entries.Record:
    actor, day = helpers.actor_date(actor, scheduled_on, "scheduled_on")
    mode = validation.require_choice(mode, "mode", MEETING_MODES)
    location = validation.optional_text(location, "location")
    agenda = validation.optional_text(agenda, "agenda", max_len=2000)
    with store.write() as conn:
        panel = helpers.get_row(conn, "involvement_panels", panel_id)
        if panel["status"] == "closed":
            raise StateError(f"panel {panel_id} is closed")
        clash = helpers.first_row(
            conn,
            "SELECT id FROM panel_meetings WHERE panel_id = ? AND scheduled_on = ?"
            " AND status != 'cancelled'",
            (panel_id, day.isoformat()),
        )
        if clash:
            raise RuleError(f"panel {panel_id} already meets on {day.isoformat()}")
        return helpers.insert_row(
            conn,
            actor,
            "panel_meetings",
            "panel.meeting_schedule",
            "panel_id scheduled_on mode location agenda",
            (panel_id, day.isoformat(), mode, location, agenda),
            audit_detail=day.isoformat(),
        )


def record_attendance(
    store: Store,
    actor: str,
    *,
    meeting_id: int,
    member_id: int,
    attended: bool = True,
    apologies: bool = False,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    if attended and apologies:
        raise ValidationError("a member cannot both attend and send apologies")
    with store.write() as conn:
        meeting = helpers.get_row(conn, "panel_meetings", meeting_id)
        if meeting["status"] == "cancelled":
            raise StateError(f"meeting {meeting_id} is cancelled")
        member = helpers.get_row(conn, "panel_members", member_id)
        if member["panel_id"] != meeting["panel_id"]:
            raise RuleError(f"member {member_id} is not on this meeting's panel")
        if member["status"] not in ("active", "paused"):
            raise RuleError(f"member {member_id} is {member['status']}; attendance not recorded")
        conn.execute(
            "INSERT INTO panel_attendance (meeting_id, member_id, attended, apologies, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (meeting_id, member_id) DO UPDATE SET attended = excluded.attended,"
            " apologies = excluded.apologies",
            (meeting_id, member_id, 1 if attended else 0, 1 if apologies else 0, helpers.now_iso()),
        )
        helpers.audit(
            conn, actor, "panel.attendance", "panel_meetings", meeting_id, f"member={member_id}"
        )
        row = helpers.must_row(
            conn,
            "SELECT * FROM panel_attendance WHERE meeting_id = ? AND member_id = ?",
            (meeting_id, member_id),
        )
        return helpers.row_dict(row)


def meeting_detail(conn: entries.Conn, meeting_id: int) -> entries.Record:
    meeting = helpers.row_dict(helpers.get_row(conn, "panel_meetings", meeting_id))
    attendance = helpers.query_dicts(
        conn,
        "SELECT a.*, m.display_name FROM panel_attendance a"
        " JOIN panel_members m ON m.id = a.member_id WHERE a.meeting_id = ?"
        " ORDER BY m.display_name",
        (meeting_id,),
    )
    meeting.update(attendance=attendance, attended_count=entries.count(attendance, "attended"))
    active = _active_member_count(conn, int(meeting["panel_id"]))
    meeting["quorum"] = (active + 1) // 2 if active else 0
    meeting["quorate"] = bool(active and meeting["attended_count"] >= meeting["quorum"])
    return meeting


def transition_meeting(
    store: Store,
    actor: str,
    meeting_id: int,
    *,
    to_status: str,
    held_on: object = None,
    notes: str = "",
) -> entries.Record:
    actor, to_status, notes = helpers.actor_choice_note(
        actor,
        to_status,
        "to_status",
        ("held", "cancelled"),
        notes,
        note_field="notes",
        note_max_len=2000,
    )
    with store.write() as conn:
        meeting = helpers.get_row(conn, "panel_meetings", meeting_id)
        if meeting["status"] != "scheduled":
            raise StateError(f"meeting {meeting_id} is already {meeting['status']}")
        if to_status == "held":
            detail = meeting_detail(conn, meeting_id)
            if not detail["attended_count"]:
                raise RuleError("record attendance before marking a meeting held")
            if not detail["quorate"]:
                raise RuleError(
                    f"meeting is not quorate: {detail['attended_count']} attended,"
                    f" quorum is {detail['quorum']}"
                )
            day = validation.require_not_future(
                validation.parse_date(held_on, "held_on")
                if held_on is not None
                else date.fromisoformat(str(meeting["scheduled_on"])),
                "held_on",
            )
            helpers.update_fields(
                conn,
                "panel_meetings",
                meeting_id,
                status="held",
                held_on=day.isoformat(),
                notes=notes or meeting["notes"],
            )
        else:
            helpers.update_fields(conn, "panel_meetings", meeting_id, status="cancelled")
        return audited(
            conn,
            actor,
            "panel.meeting_transition",
            "panel_meetings",
            meeting_id,
            meeting_detail,
            to_status,
        )


list_meetings = listing.detail_lister(
    "panel_meetings|scheduled_on, id|panel_id:int? status:str?",
    meeting_detail,
    ("parent:panel_id:involvement_panels;choice:status", ("scheduled", "held", "cancelled")),
)
