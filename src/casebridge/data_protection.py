"""Data-protection operations: rights requests and breach handling.

Operations only. Casebridge tracks deadlines and handling steps the
clinic records; it does not decide whether an exemption applies or
whether a breach is notifiable. Requester names and breach summaries
never export as a CSV register, and breach listings omit summaries.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

REQUEST_KINDS = ("access", "erasure", "rectification", "restriction", "portability", "objection")
REQUEST_STATUSES = tuple(
    "received identity_pending in_progress completed refused withdrawn".split()
)
OPEN_REQUEST_STATUSES = ("received", "identity_pending", "in_progress")
BREACH_CATEGORIES = tuple(
    "unauthorised_access loss_or_theft misdirected_disclosure "
    "ransomware accidental_deletion other".split()
)
BREACH_SEVERITIES = validation.SEVERITIES
BREACH_STATUSES = ("reported", "contained", "investigating", "notified", "closed")
ACTION_STATUSES = validation.OPEN_DONE_DROPPED


def _present_request_as_of(record: Record, day: date) -> None:
    """Stand a request on ``day``: later milestones have not happened.

    Identity verification and the terminal day are dated, so a
    verification or completion after ``day`` is hidden and the
    request reads open again. The identity-pending step and a
    deadline extension carry no day of their own, so they stand
    as recorded rather than inventing one.
    """
    verified = record["identity_verified_on"]
    if verified and date.fromisoformat(str(verified)) > day:
        record["identity_verified_on"] = None
        record["identity_method"] = ""
        verified = None
        if record["status"] == "in_progress":
            record["status"] = "received"
    completed = record["completed_on"]
    if completed and date.fromisoformat(str(completed)) > day:
        record["completed_on"] = None
        record["outcome_note"] = ""
        record["status"] = "in_progress" if verified else "received"


def _request_flags(conn: Conn, record: Record, day: date, request_id: int) -> None:
    _present_request_as_of(record, day)
    due = date.fromisoformat(str(record["due_on"]))
    record["open"] = record["status"] in OPEN_REQUEST_STATUSES
    record["overdue"] = bool(record["open"] and due < day)
    record["due_soon"] = bool(record["open"] and day <= due <= day + timedelta(days=7))
    record["days_remaining"] = (due - day).days if record["open"] else None


request_detail = listing.detail_maker("data_requests", _request_flags, id_name="request_id")


def add_request(
    store: Store,
    actor: str,
    *,
    kind: str,
    requester_name: str,
    received_on: object = None,
    person_id: int | None = None,
    assigned_staff_id: int | None = None,
    reference: str = "",
    due_days: int = 30,
) -> Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", REQUEST_KINDS)
    requester_name = validation.require_text(requester_name, "requester_name")
    received = validation.require_not_future(
        validation.optional_date(received_on, "received_on") or date.today(), "received_on"
    )
    reference = validation.optional_text(reference, "reference", max_len=80).upper()
    due_days = validation.require_int(due_days, "due_days", minimum=1, maximum=90)
    due = received + timedelta(days=due_days)
    with store.write() as conn:
        helpers.check_ref(conn, "persons", person_id)
        if assigned_staff_id is not None:
            helpers.active_staff(conn, assigned_staff_id)
        if (
            reference
            and conn.execute(
                "SELECT id FROM data_requests WHERE reference = ?", (reference,)
            ).fetchone()
            is not None
        ):
            raise RuleError(f"data request reference {reference} already exists")
        request_id = helpers.insert_fields(
            conn,
            "data_requests",
            reference=reference or "PENDING",
            kind=kind,
            requester_name=requester_name,
            person_id=person_id,
            received_on=received.isoformat(),
            due_on=due.isoformat(),
            assigned_staff_id=assigned_staff_id,
        )
        if not reference:
            conn.execute(
                "UPDATE data_requests SET reference = ? WHERE id = ?",
                (f"DP-{request_id:04d}", request_id),
            )
        helpers.audit(conn, actor, "data.request.add", "data_requests", request_id, kind)
        return request_detail(conn, request_id, as_of=received)


def _assign_request_body(
    conn: Conn, record: Record, request_id: int, assigned_staff_id: int
) -> tuple[Record, str]:
    if record["status"] not in OPEN_REQUEST_STATUSES:
        raise StateError(f"data request {request_id} is {record['status']}")
    helpers.active_staff(conn, assigned_staff_id)
    return {"assigned_staff_id": assigned_staff_id}, f"staff={assigned_staff_id}"


assign_request = listing.assign_maker(
    "data_requests", "data.request.assign", request_detail, _assign_request_body
)


def verify_identity(
    store: Store, actor: str, request_id: int, *, method: str, on: object = None
) -> Record:
    actor, method = helpers.actor_text(actor, method, "method", 200)
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        record = helpers.get_row(conn, "data_requests", request_id)
        if record["status"] not in OPEN_REQUEST_STATUSES:
            raise StateError(f"data request {request_id} is {record['status']}")
        if record["identity_verified_on"]:
            raise RuleError(f"data request {request_id} identity already verified")
        if day < date.fromisoformat(str(record["received_on"])):
            raise ValidationError("identity verification cannot precede receipt")
        helpers.update_fields(
            conn,
            "data_requests",
            request_id,
            identity_verified_on=day.isoformat(),
            identity_method=method,
            status="in_progress",
        )
        helpers.audit(
            conn, actor, "data.request.identity", "data_requests", request_id, method[:120]
        )
        return request_detail(conn, request_id, as_of=day)


def extend_request(
    store: Store,
    actor: str,
    request_id: int,
    *,
    extension_days: int,
    reason: str,
    on: object = None,
) -> Record:
    """Extend an open request, but only before its current deadline."""
    actor, extension_days = helpers.actor_int(actor, extension_days, "extension_days", 1, 60)
    reason = validation.require_text(reason, "reason", max_len=1000)
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        record = helpers.get_row(conn, "data_requests", request_id)
        if record["status"] not in OPEN_REQUEST_STATUSES:
            raise StateError(f"data request {request_id} is {record['status']}")
        if int(record["extension_days"]) + extension_days > 60:
            raise RuleError("total extension cannot exceed 60 days")
        due = date.fromisoformat(str(record["due_on"]))
        if day > due:
            raise RuleError("an extension must be recorded before the current deadline")
        new_due = due + timedelta(days=extension_days)
        conn.execute(
            "UPDATE data_requests SET due_on = ?, extension_days = extension_days + ?,"
            " extension_reason = ?, updated_at = ? WHERE id = ?",
            (new_due.isoformat(), extension_days, reason, helpers.now_iso(), request_id),
        )
        helpers.audit(conn, actor, "data.request.extend", "data_requests", request_id, reason[:120])
        return request_detail(conn, request_id, as_of=day)


def _refuse_erasure_blockers(conn: Conn, person_id: int) -> None:
    """Stop erasure while a legal hold or a held original remains.

    A hold can sit on the person's matter, intake, a document on
    their matter, or a referral from their intake/matter. An
    original still in the clinic's custody may be linked directly
    to the person or to one of their matters.
    """
    holds = conn.execute(
        "SELECT ri.record_type, ri.entity_id FROM retention_items ri"
        " WHERE ri.legal_hold = 1 AND ri.status != 'destroyed' AND ("
        "  (ri.record_type = 'matter' AND ri.entity_id IN"
        "   (SELECT id FROM matters WHERE person_id = ?))"
        "  OR (ri.record_type = 'intake' AND ri.entity_id IN"
        "   (SELECT id FROM intakes WHERE person_id = ?))"
        "  OR (ri.record_type = 'document' AND ri.entity_id IN"
        "   (SELECT d.id FROM documents d JOIN matters m ON m.id = d.matter_id"
        "    WHERE m.person_id = ?))"
        "  OR (ri.record_type = 'referral' AND ri.entity_id IN"
        "   (SELECT r.id FROM referrals r"
        "    LEFT JOIN intakes i ON i.id = r.intake_id"
        "    LEFT JOIN matters m ON m.id = r.matter_id"
        "    WHERE i.person_id = ? OR m.person_id = ?))"
        " ) ORDER BY ri.id",
        (person_id,) * 5,
    ).fetchall()
    originals = conn.execute(
        "SELECT reference FROM original_documents WHERE status = 'held'"
        " AND (person_id = ? OR matter_id IN"
        "      (SELECT id FROM matters WHERE person_id = ?))"
        " ORDER BY id",
        (person_id, person_id),
    ).fetchall()
    reasons = []
    if holds:
        named = ", ".join(f"{row['record_type']} {row['entity_id']}" for row in holds)
        reasons.append(f"legal hold on {named}")
    if originals:
        named = ", ".join(str(row["reference"]) for row in originals)
        reasons.append(f"original document {named} still in clinic custody")
    if reasons:
        raise RuleError("erasure blocked: " + "; ".join(reasons))


def transition_request(
    store: Store,
    actor: str,
    request_id: int,
    *,
    to_status: str,
    on: object = None,
    outcome_note: str = "",
) -> Record:
    actor, to_status, day, outcome_note = helpers.transition_inputs(
        actor,
        to_status,
        ("identity_pending", "in_progress", "completed", "refused", "withdrawn"),
        on,
        outcome_note,
        "to_status/on/outcome_note:2000",
    )
    validation.require_not_future(day, "on")
    if to_status in ("completed", "refused") and not outcome_note:
        raise ValidationError(f"marking a request {to_status} needs an outcome note")
    with store.write() as conn:
        record = helpers.get_row(conn, "data_requests", request_id)
        if record["status"] not in OPEN_REQUEST_STATUSES:
            raise StateError(f"data request {request_id} is {record['status']}")
        if day < date.fromisoformat(str(record["received_on"])):
            raise ValidationError("transition date cannot precede receipt")
        if to_status in ("completed", "refused") and not record["identity_verified_on"]:
            raise RuleError(f"identity must be verified before a data request is {to_status}")
        anonymised: list[str] = []
        if to_status == "completed" and record["kind"] == "erasure":
            if record["person_id"] is None:
                raise RuleError(
                    "erasure completion needs a linked person_id; nothing can be erased without one"
                )
            _refuse_erasure_blockers(conn, int(record["person_id"]))
            conn.execute(
                "UPDATE persons SET full_name = '[erased]',"
                " normalized_name = '', contact = '',"
                " monthly_income_cents = 0 WHERE id = ?",
                (record["person_id"],),
            )
            conn.execute(
                "UPDATE intakes SET summary = '[erased]' WHERE person_id = ?",
                (record["person_id"],),
            )
            conn.execute(
                "UPDATE matters SET title = '[erased]' WHERE person_id = ?", (record["person_id"],)
            )
            anonymised = [
                "persons.full_name",
                "persons.contact",
                "persons.monthly_income_cents",
                "intakes.summary",
                "matters.title",
            ]
        if (
            to_status == "in_progress"
            and record["status"] == "identity_pending"
            and not record["identity_verified_on"]
        ):
            raise RuleError("verify identity before moving to in_progress")
        terminal = to_status in ("completed", "refused", "withdrawn")
        conn.execute(
            "UPDATE data_requests SET status = ?, completed_on = ?,"
            " outcome_note = CASE WHEN ? != '' THEN ? ELSE outcome_note END, updated_at = ?"
            " WHERE id = ?",
            (
                to_status,
                day.isoformat() if terminal else None,
                outcome_note,
                outcome_note,
                helpers.now_iso(),
                request_id,
            ),
        )
        helpers.audit(
            conn,
            actor,
            f"data.request.{to_status}",
            "data_requests",
            request_id,
            outcome_note[:120],
        )
        result = request_detail(conn, request_id, as_of=day)
        if anonymised:
            result["anonymised"] = anonymised
        return result


def list_requests(
    store: Store,
    *,
    status: str | None = None,
    kind: str | None = None,
    assigned_staff_id: int | None = None,
    as_of: object = None,
) -> list[Record]:
    """Requests received by the as-of day, presented on that day.

    The status filter judges the presented status, so a request
    completed after the day still lists as open on that day.
    """
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    if status is not None:
        validation.require_choice(status, "status", REQUEST_STATUSES)
    if kind is not None:
        validation.require_choice(kind, "kind", REQUEST_KINDS)
    rows = helpers.select_rows(
        store.conn, "data_requests WHERE received_on <= ? ORDER BY due_on, id", (day.isoformat(),)
    )
    listed = [request_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    return [
        record
        for record in listed
        if (status is None or record["status"] == status)
        and (kind is None or record["kind"] == kind)
        and (assigned_staff_id is None or record["assigned_staff_id"] == assigned_staff_id)
    ]


from .data_breaches import (  # noqa: E402
    add_breach as add_breach,
    add_breach_action as add_breach_action,
    breach_detail as breach_detail,
    data_protection_report as data_protection_report,
    list_breaches as list_breaches,
    resolve_breach_action as resolve_breach_action,
    transition_breach as transition_breach,
)
