"""Visitor log: who is on site, with a named host and badge.

Operations only. A visit records that a visitor signed in to see a
named staff host, the badge they were given and when they are
expected out, so reception can produce an evacuation rollcall of
everyone still on site and spot a visitor who has overstayed.
A badge can be held by only one visitor at a time. Visitor names
and organisations are private: they never appear in reports or
CSV register exports, which carry badge, host and times only.
"""

from datetime import datetime, timezone

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, ValidationError
from .store import Store

PURPOSE_KINDS = ("appointment", "delivery", "contractor", "partner", "volunteer", "other")
VISIT_STATUSES = ("on_site", "signed_out")


def _moment(value: object) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    return validation.parse_datetime(value, "as_of")


def _visit_flags(conn: Conn, visit: Record, moment: datetime, visit_id: int) -> None:
    signed_in = validation.parse_datetime(visit["signed_in_at"], "signed_in_at")
    expected = (
        validation.parse_datetime(visit["expected_out_at"], "expected_out_at")
        if visit["expected_out_at"]
        else None
    )
    signed_out = (
        validation.parse_datetime(visit["signed_out_at"], "signed_out_at")
        if visit["signed_out_at"]
        else None
    )
    visit["overstayed"] = bool(
        visit["status"] == "on_site" and expected is not None and expected < moment
    )
    end = signed_out or moment
    visit["minutes_on_site"] = max(0, int((end - signed_in).total_seconds() // 60))


visit_detail = listing.detail_maker(
    "visitor_visits", _visit_flags, id_name="visit_id", moment=True, as_of_annotation="object"
)


def sign_in(
    store: Store,
    actor: str,
    *,
    host_staff_id: int,
    visitor_name: str,
    badge_code: str,
    signed_in_at: object = None,
    expected_out_at: object = None,
    purpose_kind: str = "appointment",
    organisation: str = "",
    premises_id: int | None = None,
    escort_required: bool = False,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    visitor_name = validation.require_text(visitor_name, "visitor_name", max_len=200)
    badge_code = validation.require_text(badge_code, "badge_code", max_len=40).upper()
    purpose_kind, organisation = helpers.choice_note(
        purpose_kind,
        "purpose_kind",
        PURPOSE_KINDS,
        organisation,
        note_field="organisation",
        note_max_len=200,
    )
    note = validation.optional_text(note, "note")
    signed_in = validation.require_moment_not_future(
        validation.parse_datetime(signed_in_at, "signed_in_at")
        if signed_in_at is not None
        else datetime.now(timezone.utc),
        "signed_in_at",
    )
    expected = (
        validation.parse_datetime(expected_out_at, "expected_out_at")
        if expected_out_at is not None
        else None
    )
    if expected is not None and expected <= signed_in:
        raise ValidationError("expected_out_at must be after signed_in_at")
    with store.write() as conn:
        helpers.active_staff(conn, host_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        clash = conn.execute(
            "SELECT id FROM visitor_visits WHERE badge_code = ? AND status = 'on_site'",
            (badge_code,),
        ).fetchone()
        if clash:
            raise RuleError(f"badge {badge_code} is already held by a visitor on site")
        visit_id = helpers.insert_fields(
            conn,
            "visitor_visits",
            premises_id=premises_id,
            host_staff_id=host_staff_id,
            visitor_name=visitor_name,
            organisation=organisation,
            purpose_kind=purpose_kind,
            badge_code=badge_code,
            escort_required=1 if escort_required else 0,
            signed_in_at=signed_in.isoformat(timespec="seconds"),
            expected_out_at=expected.isoformat(timespec="seconds") if expected else None,
            note=note,
        )
        helpers.audit(conn, actor, "visitor.sign_in", "visitor_visits", visit_id, badge_code)
        return visit_detail(conn, visit_id, as_of=signed_in)


def sign_out(
    store: Store, actor: str, visit_id: int, *, at: object = None, note: str = ""
) -> Record:
    actor = helpers.require_actor(actor)
    moment = validation.require_moment_not_future(
        validation.parse_datetime(at, "at") if at is not None else datetime.now(timezone.utc), "at"
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        visit = helpers.fetch_status(conn, "visitor_visits", visit_id, "on_site", "visitor visit")
        if moment < validation.parse_datetime(visit["signed_in_at"], "signed_in_at"):
            raise ValidationError("signed_out_at cannot be before signed_in_at")
        helpers.update_fields(
            conn,
            "visitor_visits",
            visit_id,
            status="signed_out",
            signed_out_at=moment.isoformat(timespec="seconds"),
            note=note or str(visit["note"]),
        )
        helpers.audit(
            conn, actor, "visitor.sign_out", "visitor_visits", visit_id, str(visit["badge_code"])
        )
        return visit_detail(conn, visit_id, as_of=moment)


def extend_visit(
    store: Store, actor: str, visit_id: int, *, expected_out_at: object, reason: str
) -> Record:
    """Move the expected departure later, with the reason recorded."""
    actor = helpers.require_actor(actor)
    expected = validation.parse_datetime(expected_out_at, "expected_out_at")
    reason = validation.require_text(reason, "reason", max_len=500)
    with store.write() as conn:
        visit = helpers.fetch_status(conn, "visitor_visits", visit_id, "on_site", "visitor visit")
        current = visit["expected_out_at"]
        if current and expected <= validation.parse_datetime(current, "expected_out_at"):
            raise ValidationError("new expected_out_at must be after the current one")
        if expected <= validation.parse_datetime(visit["signed_in_at"], "signed_in_at"):
            raise ValidationError("expected_out_at must be after signed_in_at")
        helpers.update_fields(
            conn,
            "visitor_visits",
            visit_id,
            expected_out_at=expected.isoformat(timespec="seconds"),
            note=reason,
        )
        helpers.audit(conn, actor, "visitor.extend", "visitor_visits", visit_id, "")
        return visit_detail(conn, visit_id)


list_visits = listing.detail_lister(
    "visitor_visits|signed_in_at, id|status:str? host_staff_id:int? as_of:object",
    visit_detail,
    ("choice:status;eq:host_staff_id;moment", VISIT_STATUSES),
)


def visitor_report(store: Store, *, as_of: object = None) -> Record:
    moment = _moment(as_of)
    visits = list_visits(store, as_of=moment)
    # Report entries omit visitor names, organisations and notes.
    entries = [
        {
            "visit_id": v["id"],
            "badge_code": v["badge_code"],
            "host_staff_id": v["host_staff_id"],
            "premises_id": v["premises_id"],
            "purpose_kind": v["purpose_kind"],
            "escort_required": bool(v["escort_required"]),
            "signed_in_at": v["signed_in_at"],
            "expected_out_at": v["expected_out_at"],
            "signed_out_at": v["signed_out_at"],
            "status": v["status"],
            "overstayed": v["overstayed"],
            "minutes_on_site": v["minutes_on_site"],
        }
        for v in visits
    ]
    by_purpose = helpers.group_entries(entries, "purpose_kind")
    return {
        "as_of": moment.isoformat(timespec="seconds"),
        "visits": entries,
        "on_site": [e for e in entries if e["status"] == "on_site"],
        "overstayed": [e for e in entries if e["overstayed"]],
        "by_purpose": by_purpose,
        "totals": {
            "visits": len(entries),
            "on_site": sum(1 for e in entries if e["status"] == "on_site"),
            "overstayed": sum(1 for e in entries if e["overstayed"]),
            "escort_required_on_site": sum(
                1 for e in entries if e["status"] == "on_site" and e["escort_required"]
            ),
            "signed_out": sum(1 for e in entries if e["status"] == "signed_out"),
        },
    }
