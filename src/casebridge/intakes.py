"""Staff, interpreters, persons, intakes, eligibility, conflict checks.

Casebridge records clinic *operations*. Eligibility bands and conflict
matches are screening aids for staff review; nothing here is legal
advice or a determination about any person's case.
"""

from . import helpers, history, validation
from .audit_tail import audited
from .entries import Record
from .errors import CasebridgeError, ConflictError, RuleError, StateError
from .intakes_conflicts import (
    CONFLICT_WARNING_KINDS,
    _blocking_hits,
    _conflict_hits,
    _conflict_state,
    _fold_name,
    _near_name,
)
from .intakes_people import (
    INTAKE_STATUSES,
    add_interpreter,
    add_person,
    add_staff,
    deactivate_staff,
    eligibility_band,
    get_intake,
    intake_detail,
    list_intakes,
    list_interpreters,
    list_persons,
    list_staff,
    update_interpreter,
    update_person,
    update_staff,
)

__all__ = [
    "CONFLICT_WARNING_KINDS",
    "INTAKE_OPEN_STATUSES",
    "INTAKE_STATUSES",
    "_blocking_hits",
    "_conflict_hits",
    "_conflict_state",
    "_fold_name",
    "_near_name",
    "accept_intake",
    "add_adverse_party",
    "add_intake",
    "add_interpreter",
    "add_person",
    "add_staff",
    "deactivate_staff",
    "decline_intake",
    "eligibility_band",
    "get_intake",
    "intake_detail",
    "list_intakes",
    "list_interpreters",
    "list_persons",
    "list_staff",
    "reset_screening",
    "screen_intake",
    "update_intake",
    "update_interpreter",
    "update_person",
    "update_staff",
]
from .settings import UserChoiceSettings, clinic_today
from .store import Store

# Screening bands come from the clinic's own published policy
# (settings.UserChoiceSettings), never from invented defaults.
INTAKE_OPEN_STATUSES = ("new", "screening", "conflict_pending")


search_persons = list_persons


def add_intake(
    store: Store,
    actor: str,
    *,
    person_id: int,
    issue_area: str,
    summary: str,
    urgency: str = "normal",
    received_on: object,
    adverse_parties: list[str] | None = None,
    clinic_timezone: str = "",
) -> Record:
    actor, issue_area = helpers.actor_choice(
        actor, issue_area, "issue_area", validation.ISSUE_AREAS
    )
    urgency = validation.require_choice(urgency, "urgency", validation.URGENCIES)
    summary = validation.require_text(summary, "summary", max_len=2000)
    received = validation.parse_date(received_on, "received_on")
    if received > validation.refusal_today(clinic_today(clinic_timezone)):
        raise RuleError(f"received_on {received} is in the future; check the date")
    adverse = [validation.require_text(a, "adverse_party") for a in (adverse_parties or [])]
    with store.write() as conn:
        helpers.get_row(conn, "persons", person_id)
        cur = conn.execute(
            "INSERT INTO intakes (person_id, issue_area, urgency, summary, status,"
            " received_on, created_at, updated_at) VALUES (?, ?, ?, ?, 'new', ?, ?, ?)",
            (
                person_id,
                issue_area,
                urgency,
                summary,
                received.isoformat(),
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        intake_id = helpers.last_id(cur)
        for name in adverse:
            conn.execute(
                "INSERT INTO adverse_parties (intake_id, full_name, normalized_name)"
                " VALUES (?, ?, ?)",
                (intake_id, name, validation.normalize_name(name)),
            )
        return audited(conn, actor, "intake.add", "intakes", intake_id, intake_detail, issue_area)


def add_adverse_party(store: Store, actor: str, intake_id: int, *, name: str) -> Record:
    """Record an opponent learned after the intake was created.

    On a screened intake the conflict check reruns in the same
    transaction: a blocking hit moves the intake to conflict_pending
    (the attention report then alerts a supervisor) and a warning
    stays a human decision. An opponent learned after acceptance is
    still recorded and rechecked on the open matter's intake, so a
    hit reaches a supervisor instead of being rejected into oblivion;
    only a declined intake is closed. A duplicate name is refused,
    never doubled.
    """
    actor, name = helpers.actor_text(actor, name, "adverse_party")
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in (*INTAKE_OPEN_STATUSES, "accepted"):
            raise StateError(f"intake {intake_id} is {intake['status']}; opponents cannot be added")
        existing = conn.execute(
            "SELECT full_name FROM adverse_parties WHERE intake_id = ?", (intake_id,)
        ).fetchall()
        if any(_fold_name(row["full_name"]) == _fold_name(name) for row in existing):
            raise RuleError(f"adverse party {name} is already recorded on intake {intake_id}")
        conn.execute(
            "INSERT INTO adverse_parties (intake_id, full_name, normalized_name) VALUES (?, ?, ?)",
            (intake_id, name, validation.normalize_name(name)),
        )
        helpers.audit(conn, actor, "intake.adverse_add", "intakes", intake_id, name)
        if intake["status"] in ("screening", "conflict_pending", "accepted"):
            hits = _conflict_hits(conn, intake)
            conflict_status, status = _conflict_state(hits)
            if intake["status"] == "accepted":
                status = "accepted"
            note = "; ".join(f"{h['kind']}: {h['name']}" for h in hits)
            history.remember(conn, "intakes", intake)
            helpers.update_fields(
                conn,
                "intakes",
                intake_id,
                status=status,
                conflict_status=conflict_status,
                conflict_note=note,
            )
            helpers.audit(
                conn,
                actor,
                "intake.conflict_recheck",
                "intakes",
                intake_id,
                f"conflict={conflict_status} {note}".strip(),
            )
        return intake_detail(conn, intake_id)


def screen_intake(
    store: Store, actor: str, intake_id: int, *, screener_id: int, choices: UserChoiceSettings
) -> Record:
    """Run eligibility banding and the conflict check; move to screening."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] != "new":
            raise StateError(
                f"intake {intake_id} is {intake['status']}; already screened, cannot re-screen"
            )
        screener = helpers.get_row(conn, "staff", screener_id)
        if not screener["active"]:
            raise RuleError(f"staff {screener_id} is inactive")
        person = helpers.get_row(conn, "persons", intake["person_id"])
        band = eligibility_band(person["household_size"], person["monthly_income_cents"], choices)
        hits = _conflict_hits(conn, intake)
        conflict_status, status = _conflict_state(hits)
        note = "; ".join(f"{h['kind']}: {h['name']}" for h in hits)
        history.remember(conn, "intakes", intake)
        helpers.update_audited(
            conn,
            actor,
            "intakes",
            intake_id,
            "intake.screen",
            "status screener_id eligibility eligibility_note conflict_status conflict_note",
            (
                status,
                screener_id,
                band["band"],
                f"limit_cents={band['limit_cents']}",
                conflict_status,
                note,
            ),
            audit_detail=f"eligibility={band['band']} conflict={conflict_status}",
        )
        result = intake_detail(conn, intake_id)
        result["eligibility_detail"] = band
        result["conflict_hits"] = hits
        return result


def decline_intake(store: Store, actor: str, intake_id: int, *, reason: str) -> Record:
    """Decline an intake that has not been accepted.

    An accepted intake has a matter; declining it would hide that
    matter's opponents from conflict screening while the matter is
    still open, so it is refused and the matter must be closed
    through the matter workflow instead.
    """
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in INTAKE_OPEN_STATUSES:
            raise StateError(f"intake {intake_id} is {intake['status']}; cannot decline")
        history.remember(conn, "intakes", intake)
        helpers.update_fields(conn, "intakes", intake_id, status="declined", decision_reason=reason)
        return audited(conn, actor, "intake.decline", "intakes", intake_id, intake_detail, reason)


def accept_intake(
    store: Store,
    actor: str,
    intake_id: int,
    *,
    title: str,
    opened_on: object,
    lead_staff_id: int | None = None,
    override_reason: str = "",
    supervisor_id: int | None = None,
) -> Record:
    """Accept a screened intake and open its matter with a checklist.

    A conflict hit or an over-band eligibility result blocks acceptance
    unless a named supervisor records an override reason.
    """
    from .matters import _check_lead, create_matter_for_intake

    actor, title = helpers.actor_text(actor, title, "title")
    opened = validation.parse_date(opened_on, "opened_on")
    override_reason = validation.optional_text(override_reason, "override_reason")
    # One transaction for recheck, persistence and acceptance: BEGIN
    # IMMEDIATE stops another writer turning the opponent into a client
    # between the recheck read and the accept decision. A refusal is
    # raised only after this transaction commits, so the pending
    # warning it recorded is never rolled back with the refusal.
    refusal: Exception | None = None
    matter: Record | None = None
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in ("screening", "conflict_pending"):
            raise StateError(
                f"intake {intake_id} is {intake['status']}; screen it before accepting"
            )
        fresh_hits = _conflict_hits(conn, intake)
        conflict_status, status = _conflict_state(fresh_hits)
        note = "; ".join(f"{h['kind']}: {h['name']}" for h in fresh_hits)
        if (conflict_status, status, note) != (
            intake["conflict_status"],
            intake["status"],
            intake["conflict_note"],
        ):
            history.remember(conn, "intakes", intake, opened)
            helpers.update_fields(
                conn,
                "intakes",
                intake_id,
                status=status,
                conflict_status=conflict_status,
                conflict_note=note,
            )
            helpers.audit(
                conn,
                actor,
                "intake.conflict_recheck",
                "intakes",
                intake_id,
                f"conflict={conflict_status} {note}".strip(),
            )
            intake = helpers.get_row(conn, "intakes", intake_id)
        blockers = []
        if _blocking_hits(fresh_hits):
            blockers.append("conflict check has a hit")
        if intake["eligibility"] == "over":
            blockers.append("household income is over the eligibility band")
        if intake["eligibility"] == "borderline":
            blockers.append("household income is in the borderline band")
        if blockers and (not override_reason or supervisor_id is None):
            refusal = ConflictError(
                "cannot accept: "
                + "; ".join(blockers)
                + " (a supervisor override with a reason is required)"
            )
        elif blockers:
            try:
                supervisor = helpers.get_row(conn, "staff", supervisor_id)
            except CasebridgeError as exc:
                refusal = exc
            else:
                if supervisor["role"] != "supervisor" or not supervisor["active"]:
                    refusal = RuleError("override must come from an active supervisor")
        if refusal is None and lead_staff_id is not None:
            try:
                _check_lead(conn, lead_staff_id)
            except CasebridgeError as exc:
                refusal = exc
        if refusal is None:
            matter = create_matter_for_intake(
                conn, actor, intake, title=title, opened_on=opened, lead_staff_id=lead_staff_id
            )
            history.remember(conn, "intakes", intake, opened)
            helpers.update_fields(
                conn, "intakes", intake_id, status="accepted", decision_reason=override_reason
            )
            helpers.audit(
                conn,
                actor,
                "intake.accept",
                "intakes",
                intake_id,
                f"matter={matter['id']}" + (f" override: {override_reason}" if blockers else ""),
            )
    if refusal is not None:
        raise refusal
    if matter is None:  # pragma: no cover - refusal covers every other path
        raise StateError(f"intake {intake_id} could not be accepted")
    return matter


def update_intake(
    store: Store,
    actor: str,
    intake_id: int,
    *,
    summary: str,
    issue_area: str,
    received_on: object,
    clinic_timezone: str = "",
) -> Record:
    actor, issue_area = helpers.actor_choice(
        actor, issue_area, "issue_area", validation.ISSUE_AREAS
    )
    summary = validation.require_text(summary, "summary", max_len=2000)
    received = validation.parse_date(received_on, "received_on")
    if received > validation.refusal_today(clinic_today(clinic_timezone)):
        raise RuleError(f"received_on {received} is in the future; check the date")
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in (*INTAKE_OPEN_STATUSES, "accepted"):
            raise StateError(f"intake {intake_id} is {intake['status']}; only open intakes edit")
        history.remember(conn, "intakes", intake)
        helpers.update_fields(
            conn,
            "intakes",
            intake_id,
            summary=summary,
            issue_area=issue_area,
            received_on=received.isoformat(),
        )
        return audited(
            conn, actor, "intake.update", "intakes", intake_id, intake_detail, issue_area
        )


def reset_screening(store: Store, actor: str, intake_id: int, *, reason: str) -> Record:
    """Undo a screening so it can be redone by the right screener."""
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in ("screening", "conflict_pending"):
            raise StateError(f"intake {intake_id} is {intake['status']}; no screening to reset")
        history.remember(conn, "intakes", intake)
        helpers.update_fields(
            conn,
            "intakes",
            intake_id,
            status="new",
            screener_id=None,
            eligibility="unassessed",
            eligibility_note="",
            conflict_status="unchecked",
            conflict_note="",
        )
        return audited(
            conn, actor, "intake.reset_screening", "intakes", intake_id, intake_detail, reason
        )
