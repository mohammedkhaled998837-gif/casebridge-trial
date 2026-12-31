"""Partnership memoranda of understanding and joint protocols.

An MOU with a partner organisation moves draft -> signed -> active
(one active per partner), carries commitments for each side, and
holds versioned joint-working protocols (referral, data sharing,
safeguarding, meetings, escalation) with response-time standards.
Expiry and review reporting keeps agreements from lapsing quietly.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .store import Store

MOU_STATUSES = ("draft", "signed", "active", "expired", "terminated")
TRANSITIONS = {
    "draft": ("signed", "terminated"),
    "signed": ("active", "terminated"),
    "active": ("expired", "terminated"),
    "expired": (),
    "terminated": (),
}
SIDES = ("clinic", "partner", "joint")
COMMITMENT_STATUSES = validation.OPEN_DONE_DROPPED
PROTOCOL_AREAS = ("referral", "data_sharing", "safeguarding", "meetings", "escalation", "other")


def create_mou(
    store: Store,
    actor: str,
    *,
    partner_id: int,
    title: str,
    starts_on: object = None,
    ends_on: object = None,
    review_on: object = None,
    scope: str = "",
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    starts = validation.parse_date(starts_on, "starts_on") if starts_on is not None else None
    ends = validation.parse_date(ends_on, "ends_on") if ends_on is not None else None
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    if starts and ends and ends < starts:
        raise RuleError("ends_on must not be before starts_on")
    with store.write() as conn:
        partner = helpers.get_row(conn, "partners", partner_id)
        if not partner["active"]:
            raise StateError(f"partner {partner_id} is inactive")
        mou_id = helpers.insert_fields(
            conn,
            "partnership_mous",
            partner_id=partner_id,
            title=title,
            starts_on=entries.iso_or_none(starts),
            ends_on=entries.iso_or_none(ends),
            review_on=entries.iso_or_none(review),
            scope=validation.optional_text(scope, "scope"),
        )
        return audit_row(conn, actor, "partnership.mou_create", "partnership_mous", mou_id, title)


def transition_mou(
    store: Store, actor: str, mou_id: int, status: str, *, on: object = None
) -> entries.Record:
    actor, status, when = helpers.choice_day_inputs(actor, status, MOU_STATUSES, on, "status/on")
    validation.require_not_future(when, "on")
    with store.write() as conn:
        mou = helpers.get_row(conn, "partnership_mous", mou_id)
        if status not in TRANSITIONS[str(mou["status"])]:
            raise StateError(f"MOU {mou_id} cannot move {mou['status']} -> {status}")
        if status == "signed" and not mou["starts_on"]:
            raise RuleError("an MOU needs a start date before signing")
        if status == "active":
            other = conn.execute(
                "SELECT id FROM partnership_mous WHERE partner_id = ? AND status = 'active'"
                " AND id != ?",
                (mou["partner_id"], mou_id),
            ).fetchone()
            if other:
                raise RuleError(f"MOU {other['id']} is already active for this partner")
            protocols = helpers.row_count(
                conn, "joint_protocols WHERE mou_id = ? AND active = 1", (mou_id,)
            )
            if not protocols:
                raise RuleError("an MOU needs at least one active joint protocol to activate")
        helpers.update_fields(
            conn,
            "partnership_mous",
            mou_id,
            status=status,
            signed_on=helpers.keep_unless(when.isoformat(), status, "signed"),
        )
        return audit_row(
            conn, actor, "partnership.mou_transition", "partnership_mous", mou_id, status
        )


list_mous = listing.row_lister(
    "partnership_mous|ends_on, id|partner_id:int? status:str?",
    "*",
    ("eq:partner_id;choice:status", MOU_STATUSES),
)


def add_commitment(
    store: Store,
    actor: str,
    *,
    mou_id: int,
    title: str,
    side: str = "joint",
    owner_staff_id: int | None = None,
    due_on: object = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    side = validation.require_choice(side, "side", SIDES)
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    with store.write() as conn:
        mou = helpers.get_row(conn, "partnership_mous", mou_id)
        if mou["status"] in ("expired", "terminated"):
            raise StateError(f"MOU {mou_id} is {mou['status']}")
        helpers.check_ref(conn, "staff", owner_staff_id)
        commitment_id = helpers.insert_fields(
            conn,
            "mou_commitments",
            mou_id=mou_id,
            side=side,
            title=title,
            owner_staff_id=owner_staff_id,
            due_on=entries.iso_or_none(due),
        )
        return audit_row(
            conn, actor, "partnership.commitment_add", "mou_commitments", commitment_id, side
        )


def complete_commitment(
    store: Store,
    actor: str,
    commitment_id: int,
    *,
    status: str = "done",
    evidence_note: str = "",
    on: object = None,
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, status, "status", ("done", "dropped"))
    if status == "done" and not evidence_note.strip():
        raise RuleError("completing a commitment needs an evidence note")
    when = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(when, "on")
    with store.write() as conn:
        commitment = helpers.get_row(conn, "mou_commitments", commitment_id)
        if commitment["status"] != "open":
            raise StateError(f"commitment {commitment_id} is already {commitment['status']}")
        helpers.update_fields(
            conn,
            "mou_commitments",
            commitment_id,
            status=status,
            completed_on=when.isoformat(),
            evidence_note=validation.optional_text(evidence_note, "evidence_note"),
        )
        helpers.audit(
            conn, actor, "partnership.commitment_complete", "mou_commitments", commitment_id, status
        )
        return helpers.fetch_dict(conn, "mou_commitments", commitment_id)


def add_protocol(
    store: Store,
    actor: str,
    *,
    mou_id: int,
    title: str,
    area: str = "referral",
    steps: str = "",
    response_days: int = 5,
    review_on: object = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    area = validation.require_choice(area, "area", PROTOCOL_AREAS)
    response_days = validation.require_int(response_days, "response_days", minimum=1, maximum=365)
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    with store.write() as conn:
        mou = helpers.get_row(conn, "partnership_mous", mou_id)
        if mou["status"] in ("expired", "terminated"):
            raise StateError(f"MOU {mou_id} is {mou['status']}")
        existing = conn.execute(
            "SELECT MAX(version) AS v FROM joint_protocols WHERE mou_id = ? AND area = ?",
            (mou_id, area),
        ).fetchone()
        version = int(existing["v"] or 0) + 1
        conn.execute(
            "UPDATE joint_protocols SET active = 0, updated_at = ?"
            " WHERE mou_id = ? AND area = ? AND active = 1",
            (helpers.now_iso(), mou_id, area),
        )
        protocol_id = helpers.insert_fields(
            conn,
            "joint_protocols",
            mou_id=mou_id,
            title=title,
            area=area,
            steps=validation.optional_text(steps, "steps", max_len=5000),
            response_days=response_days,
            version=version,
            review_on=entries.iso_or_none(review),
        )
        helpers.audit(
            conn,
            actor,
            "partnership.protocol_add",
            "joint_protocols",
            protocol_id,
            f"{area} v{version}",
        )
        return helpers.fetch_dict(conn, "joint_protocols", protocol_id)


list_protocols = listing.row_lister(
    "joint_protocols|area, version|mou_id:int! include_inactive:bool=False",
    "*",
    "unless:include_inactive:active = 1;eq:mou_id",
)


def _present_mou_as_of(mou: entries.Record, day: date) -> entries.Record:
    """The MOU as it stood on ``day``, from its dated milestones.

    Signing is dated, so an MOU signed after the day was still a
    draft on it -- unless its period had already started by that
    day. An MOU entered later for a period already running (starts
    in January, signed and activated when the paperwork is filed)
    must not vanish from that period's follow-up list: its expiry
    and review dates were already counting. Activation, expiry and
    termination carry no recorded day, so those statuses stand as
    recorded rather than inventing a day for them.
    """
    presented = dict(mou)
    signed_on = mou["signed_on"]
    if signed_on and str(signed_on) > day.isoformat():
        presented["signed_on"] = None
        starts_on = mou["starts_on"]
        if not starts_on or str(starts_on) > day.isoformat():
            presented["status"] = "draft"
    return presented


def _commitment_status_as_of(commitment: entries.Record, day: date) -> str:
    completed_on = commitment["completed_on"]
    if completed_on and str(completed_on) > day.isoformat():
        return "open"
    return str(commitment["status"])


def _partnership_report_body(store: Store, day: date) -> entries.Record:
    mous = list_mous(store)
    rows = []
    for raw_mou in mous:
        mou = _present_mou_as_of(raw_mou, day)
        commitments = helpers.select_rows(
            store.conn, "mou_commitments WHERE mou_id = ? ORDER BY id", (mou["id"],)
        )
        by_status: dict[str, int] = {}
        overdue = 0
        for commitment in commitments:
            status = _commitment_status_as_of(commitment, day)
            by_status[status] = by_status.get(status, 0) + 1
            due_on = commitment["due_on"]
            if status == "open" and due_on and str(due_on) < day.isoformat():
                overdue += 1
        protocols = list_protocols(store, mou_id=int(mou["id"]))
        rows.append(
            {
                **mou,
                "commitments_by_status": by_status,
                "overdue_commitments": int(overdue),
                "active_protocols": len(protocols),
                "protocols_review_overdue": [
                    int(proto["id"])
                    for proto in protocols
                    if proto["review_on"] and str(proto["review_on"]) < day.isoformat()
                ],
                "protocol_areas": sorted({str(p["area"]) for p in protocols}),
                "expiring_soon": bool(
                    mou["status"] == "active"
                    and mou["ends_on"]
                    and day.isoformat()
                    <= str(mou["ends_on"])
                    <= (day + timedelta(days=90)).isoformat()
                ),
                "review_overdue": bool(
                    mou["status"] in ("signed", "active")
                    and mou["review_on"]
                    and str(mou["review_on"]) < day.isoformat()
                ),
            }
        )
    return {
        "as_of": day.isoformat(),
        "mous": rows,
        "totals": {
            "mous": len(rows),
            "active": sum(1 for r in rows if r["status"] == "active"),
            **helpers.flag_totals(rows, "expiring_soon review_overdue"),
            "overdue_commitments": entries.field_sum(rows, "overdue_commitments"),
            "protocols_review_overdue": sum(len(r["protocols_review_overdue"]) for r in rows),
        },
    }


partnership_report = listing.report_maker(_partnership_report_body)


list_commitments = listing.row_lister(
    "mou_commitments|due_on, id|mou_id:int? status:str?",
    "*",
    ("eq:mou_id;choice:status", COMMITMENT_STATUSES),
)
