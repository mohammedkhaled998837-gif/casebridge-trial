"""Pro bono panel: external volunteers, matching and placements.

Operations only. Matching is an explainable administrative shortlist
(issue coverage, language, remaining capacity, recorded exclusions,
fair rotation). It never assesses the merits of a matter, and a human
coordinator decides who is offered what. Exclusions are names a panel
member has told the clinic they cannot act against or for; matching
folds case, accents and punctuation the same way conflict checks do.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record, Row, StrList
from .errors import RuleError, StateError, ValidationError
from .store import Store

MEMBER_STATUSES = ("active", "paused", "left")
PLACEMENT_STATUSES = ("offered", "accepted", "declined", "completed", "withdrawn")
OPEN_PLACEMENTS = ("offered", "accepted")


def _parse_issue_areas(value: object) -> StrList:
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, list):
        parts = list(value)
    else:
        raise ValidationError("issue_areas must be a comma-separated list of issue areas")
    if not parts:
        raise ValidationError("issue_areas must name at least one issue area")
    areas = {
        validation.require_choice(str(p).strip(), "issue_area", validation.ISSUE_AREAS)
        for p in parts
    }
    return [area for area in validation.ISSUE_AREAS if area in areas]


def _exclusion_names(exclusions: str) -> StrList:
    return [validation.normalize_name(part) for part in exclusions.split(";") if part.strip()]


def _open_count(conn: Conn, member_id: int, statuses: tuple[str, ...]) -> int:
    placeholders = ", ".join("?" for _ in statuses)
    return helpers.row_count(
        conn,
        f"probono_placements WHERE member_id = ? AND status IN ({placeholders})",
        (member_id, *statuses),
    )


def _placement_status_as_of(placement: Record, day: date) -> str | None:
    """The placement's status on ``day``, or None if not yet offered.

    Each step counts from its own recorded day: an offer answered
    after the day was still only offered on it, and a placement
    completed after the day was still accepted work on it, so a
    past-day report keeps that day's panel instead of today's.
    """
    if str(placement["offered_on"]) > day.isoformat():
        return None
    responded = placement["responded_on"]
    if responded is None or str(responded) > day.isoformat():
        return "offered"
    completed = placement["completed_on"]
    if str(placement["status"]) == "completed" and (
        completed is None or str(completed) > day.isoformat()
    ):
        return "accepted"
    return str(placement["status"])


def member_detail(conn: Conn, member_id: int, *, as_of: date | None = None) -> Record:
    member = helpers.row_dict(helpers.get_row(conn, "probono_members", member_id))
    if as_of is None:
        counts = helpers.group_counts(
            conn, "status", "probono_placements WHERE member_id = ?", (member_id,)
        )
        hours = helpers.sum_rows(
            conn,
            "hours_minutes",
            "probono_placements WHERE member_id = ? AND status = 'completed'",
            (member_id,),
        )
    else:
        counts = {}
        hours = 0
        placements = helpers.select_rows(
            conn, "probono_placements WHERE member_id = ?", (member_id,)
        )
        for placement in placements:
            status = _placement_status_as_of(placement, as_of)
            if status is None:
                continue
            counts[status] = counts.get(status, 0) + 1
            if status == "completed":
                hours += int(placement["hours_minutes"])
        if member["left_on"] is not None and str(member["left_on"]) > as_of.isoformat():
            # They had not left yet on the report day.
            member["status"] = "active"
            member["left_on"] = None
    member["placement_counts"] = {s: counts.get(s, 0) for s in PLACEMENT_STATUSES}
    member["open_placements"] = counts.get("offered", 0) + counts.get("accepted", 0)
    member["remaining_capacity"] = max(0, int(member["capacity"]) - member["open_placements"])
    member["completed_hours_minutes"] = int(hours)
    decided = counts.get("accepted", 0) + counts.get("completed", 0) + counts.get("declined", 0)
    taken = counts.get("accepted", 0) + counts.get("completed", 0)
    member["acceptance_rate_pct"] = round(100 * taken / decided, 1) if decided else None
    return member


def add_member(
    store: Store,
    actor: str,
    *,
    full_name: str,
    firm: str = "",
    contact: str = "",
    issue_areas: object,
    languages: object = "en",
    capacity: int = 2,
    joined_on: object = None,
    exclusions: str = "",
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    full_name = validation.require_text(full_name, "full_name")
    firm = validation.optional_text(firm, "firm", max_len=200)
    contact = validation.optional_text(contact, "contact", max_len=200)
    areas = _parse_issue_areas(issue_areas)
    langs = validation.parse_languages(languages)
    capacity = validation.require_int(capacity, "capacity", minimum=1, maximum=100)
    joined = validation.parse_date(joined_on, "joined_on") if joined_on is not None else None
    if joined is not None:
        validation.require_not_future(joined, "joined_on")
    exclusions = validation.optional_text(exclusions, "exclusions")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        duplicate = conn.execute(
            "SELECT id FROM probono_members WHERE normalized_name = ? AND firm = ?",
            (validation.normalize_name(full_name), firm),
        ).fetchone()
        if duplicate:
            raise RuleError(
                f"pro bono member '{full_name}' at '{firm}' already exists (id {duplicate['id']})"
            )
        member_id = helpers.insert_fields(
            conn,
            "probono_members",
            full_name=full_name,
            normalized_name=validation.normalize_name(full_name),
            firm=firm,
            contact=contact,
            issue_areas=",".join(areas),
            languages=",".join(langs),
            capacity=capacity,
            joined_on=joined.isoformat() if joined else None,
            exclusions=exclusions,
            note=note,
        )
        helpers.audit(conn, actor, "probono.member_add", "probono_members", member_id, full_name)
        return member_detail(conn, member_id)


list_members = listing.detail_lister(
    "probono_members|full_name, id|status:str?",
    member_detail,
    (("choice", "status", "status", MEMBER_STATUSES),),
)


def transition_member(
    store: Store, actor: str, member_id: int, *, to_status: str, on: object = None
) -> Record:
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "status", MEMBER_STATUSES)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        member = helpers.get_row(conn, "probono_members", member_id)
        if member["status"] == to_status:
            raise StateError(f"pro bono member {member_id} is already {to_status}")
        if to_status == "left":
            open_count = _open_count(conn, member_id, OPEN_PLACEMENTS)
            if open_count:
                raise RuleError(
                    f"pro bono member {member_id} has {open_count} open placement(s);"
                    " resolve them before recording them as left"
                )
        helpers.update_fields(
            conn,
            "probono_members",
            member_id,
            status=to_status,
            left_on=day.isoformat() if to_status == "left" else None,
        )
        helpers.audit(
            conn, actor, "probono.member_transition", "probono_members", member_id, to_status
        )
        return member_detail(conn, member_id)


def _matter_parties(conn: Conn, matter: Row) -> StrList:
    person = helpers.get_row(conn, "persons", int(matter["person_id"]))
    names = [validation.normalize_name(str(person["full_name"]))]
    adverse = conn.execute(
        "SELECT normalized_name FROM adverse_parties WHERE intake_id = ?",
        (int(matter["intake_id"]),),
    ).fetchall()
    names.extend(str(r["normalized_name"]) for r in adverse)
    return names


def _assess(conn: Conn, member: Record, matter: Row) -> Record:
    """Explainable match score for one member against one matter."""
    reasons: StrList = []
    blockers: StrList = []
    score = 0
    if member["status"] != "active":
        blockers.append(f"member is {member['status']}")
    if str(matter["issue_area"]) in str(member["issue_areas"]).split(","):
        score += 40
        reasons.append(f"covers {matter['issue_area']} (+40)")
    else:
        blockers.append(f"does not cover {matter['issue_area']}")
    person = helpers.get_row(conn, "persons", int(matter["person_id"]))
    if str(person["language"]) in str(member["languages"]).split(","):
        score += 25
        reasons.append(f"speaks client language {person['language']} (+25)")
    else:
        reasons.append(f"does not speak client language {person['language']} (+0)")
    if int(member["remaining_capacity"]) > 0:
        score += 20
        reasons.append(f"{member['remaining_capacity']} capacity slot(s) free (+20)")
    else:
        blockers.append("at capacity")
    parties = set(_matter_parties(conn, matter))
    hits = [name for name in _exclusion_names(str(member["exclusions"])) if name in parties]
    if hits:
        blockers.append("recorded exclusion matches a party to this matter")
    completed = int(member["placement_counts"]["completed"])
    rotation = min(10, 2 * completed)
    if rotation:
        score -= rotation
        reasons.append(f"fair rotation after {completed} completed placement(s) (-{rotation})")
    return {
        "member_id": int(member["id"]),
        "full_name": member["full_name"],
        "firm": member["firm"],
        "status": member["status"],
        "score": score,
        "eligible": not blockers,
        "reasons": reasons,
        "blockers": blockers,
        "remaining_capacity": member["remaining_capacity"],
        "acceptance_rate_pct": member["acceptance_rate_pct"],
    }


def match_candidates(store: Store, *, matter_id: int) -> Record:
    matter = helpers.get_row(store.conn, "matters", matter_id)
    candidates = [
        _assess(store.conn, member_detail(store.conn, int(r["id"])), matter)
        for r in store.conn.execute("SELECT id FROM probono_members").fetchall()
    ]
    candidates.sort(
        key=lambda c: (
            not c["eligible"],
            -int(c["score"]),
            -int(c["remaining_capacity"]),
            str(c["full_name"]),
        )
    )
    return {
        "matter_id": matter_id,
        "issue_area": matter["issue_area"],
        "candidates": candidates,
        "eligible_count": sum(1 for c in candidates if c["eligible"]),
    }


def offer_placement(
    store: Store,
    actor: str,
    *,
    member_id: int,
    matter_id: int,
    offered_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    offered = (
        validation.parse_date(offered_on, "offered_on") if offered_on is not None else date.today()
    )
    validation.require_not_future(offered, "offered_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        member = member_detail(conn, member_id)
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise RuleError(f"matter {matter_id} is closed; cannot offer a placement")
        assessment = _assess(conn, member, matter)
        if not assessment["eligible"]:
            raise RuleError(
                "member cannot be offered this matter: " + "; ".join(assessment["blockers"])
            )
        duplicate = conn.execute(
            "SELECT id FROM probono_placements WHERE member_id = ? AND matter_id = ?"
            " AND status IN ('offered', 'accepted')",
            (member_id, matter_id),
        ).fetchone()
        if duplicate:
            raise RuleError(
                f"member {member_id} already has an open placement on matter {matter_id}"
                f" (id {duplicate['id']})"
            )
        accepted = conn.execute(
            "SELECT id FROM probono_placements WHERE matter_id = ? AND status = 'accepted'",
            (matter_id,),
        ).fetchone()
        if accepted:
            raise RuleError(
                f"matter {matter_id} already has an accepted placement (id {accepted['id']})"
            )
        placement_id = helpers.insert_fields(
            conn,
            "probono_placements",
            member_id=member_id,
            matter_id=matter_id,
            offered_on=offered.isoformat(),
            note=note,
        )
        helpers.audit(
            conn,
            actor,
            "probono.offer",
            "probono_placements",
            placement_id,
            f"member={member_id} matter={matter_id} score={assessment['score']}",
        )
        return helpers.row_dict(helpers.get_row(conn, "probono_placements", placement_id))


def resolve_placement(
    store: Store,
    actor: str,
    placement_id: int,
    *,
    to_status: str,
    on: object = None,
    hours_minutes: int | None = None,
    decline_reason: str = "",
    note: str = "",
) -> Record:
    actor, to_status, day, decline_reason = helpers.transition_inputs(
        actor, to_status, PLACEMENT_STATUSES, on, decline_reason, "status/on/decline_reason:500"
    )
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if hours_minutes is not None:
        hours_minutes = validation.require_int(
            hours_minutes, "hours_minutes", minimum=0, maximum=100_000
        )
    allowed = {
        "offered": ("accepted", "declined", "withdrawn"),
        "accepted": ("completed", "withdrawn"),
    }
    with store.write() as conn:
        placement = helpers.get_row(conn, "probono_placements", placement_id)
        current = str(placement["status"])
        if to_status not in allowed.get(current, ()):
            raise StateError(f"placement {placement_id} is {current}; cannot move to {to_status}")
        if to_status == "declined" and not decline_reason:
            raise ValidationError("decline_reason is required when a placement is declined")
        if to_status == "accepted":
            member = member_detail(conn, int(placement["member_id"]))
            if member["status"] != "active":
                raise RuleError(f"member is {member['status']}; cannot accept a placement")
            if _open_count(conn, int(placement["member_id"]), ("accepted",)) >= int(
                member["capacity"]
            ):
                raise RuleError("member is at capacity for accepted placements")
            clash = conn.execute(
                "SELECT id FROM probono_placements WHERE matter_id = ?"
                " AND status = 'accepted' AND id != ?",
                (int(placement["matter_id"]), placement_id),
            ).fetchone()
            if clash:
                raise RuleError(f"matter already has an accepted placement (id {clash['id']})")
        responded = day.isoformat() if current == "offered" else placement["responded_on"]
        completed = day.isoformat() if to_status == "completed" else placement["completed_on"]
        hours = hours_minutes if hours_minutes is not None else int(placement["hours_minutes"])
        helpers.update_fields(
            conn,
            "probono_placements",
            placement_id,
            status=to_status,
            responded_on=responded,
            completed_on=completed,
            hours_minutes=hours,
            decline_reason=decline_reason or placement["decline_reason"],
            note=helpers.keep_empty(note),
        )
        helpers.audit(conn, actor, "probono.resolve", "probono_placements", placement_id, to_status)
        return helpers.row_dict(helpers.get_row(conn, "probono_placements", placement_id))


list_placements = listing.row_lister(
    "probono_placements|offered_on, id|member_id:int? matter_id:int? status:str?",
    "*",
    (
        ("parent", "member_id", "member_id", "probono_members"),
        ("parent", "matter_id", "matter_id", "matters"),
        ("choice", "status", "status", PLACEMENT_STATUSES),
    ),
)


def probono_report(store: Store, *, as_of: object = None, stale_offer_days: int | None) -> Record:
    """Panel report; stale offers judged only by the clinic's target.

    ``stale_offer_days`` must be passed explicitly: a number is the
    clinic's own choice, and None means stale is not assessed. The
    program invents no target of its own.
    """
    if stale_offer_days is not None:
        stale_offer_days = validation.require_int(
            stale_offer_days, "stale_offer_days", minimum=0, maximum=3650
        )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    members = [
        member_detail(store.conn, int(row["id"]), as_of=day)
        for row in helpers.select_rows(
            store.conn,
            "probono_members WHERE joined_on IS NULL OR joined_on <= ? ORDER BY full_name, id",
            (day.isoformat(),),
        )
    ]
    stale: list[Record] = []
    if stale_offer_days is not None:
        stale_before = (day - timedelta(days=stale_offer_days)).isoformat()
        stale = [
            placement
            for placement in helpers.select_rows(
                store.conn,
                "probono_placements WHERE offered_on < ? ORDER BY offered_on, id",
                (stale_before,),
            )
            if _placement_status_as_of(placement, day) == "offered"
        ]
        for placement in stale:
            placement["status"] = "offered"
    totals = {
        "members": len(members),
        "active_members": sum(1 for m in members if m["status"] == "active"),
        "free_capacity": sum(
            int(m["remaining_capacity"]) for m in members if m["status"] == "active"
        ),
        "open_placements": sum(int(m["open_placements"]) for m in members),
        "completed_placements": sum(int(m["placement_counts"]["completed"]) for m in members),
        "completed_hours_minutes": sum(int(m["completed_hours_minutes"]) for m in members),
        "stale_offers": len(stale),
    }
    uncovered = [
        area
        for area in validation.ISSUE_AREAS
        if not any(
            m["status"] == "active" and area in str(m["issue_areas"]).split(",") for m in members
        )
    ]
    return helpers.report_dict(
        day,
        stale_offer_days=stale_offer_days,
        totals=totals,
        members=members,
        stale_offers=stale,
        uncovered_issue_areas=uncovered,
    )
