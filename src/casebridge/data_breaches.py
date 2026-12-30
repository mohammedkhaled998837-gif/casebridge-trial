"""Data-protection breach log, breach actions and the data-protection report."""

import statistics
from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .data_protection import list_requests
from .errors import RuleError, StateError, ValidationError
from .store import Store

REQUEST_KINDS = ("access", "erasure", "rectification", "restriction", "portability", "objection")
BREACH_CATEGORIES = tuple(
    "unauthorised_access loss_or_theft misdirected_disclosure "
    "ransomware accidental_deletion other".split()
)
BREACH_SEVERITIES = validation.SEVERITIES
BREACH_STATUSES = ("reported", "contained", "investigating", "notified", "closed")


def _after(record: entries.Record, field: str, day: date) -> bool:
    value = record[field]
    return bool(value) and date.fromisoformat(str(value)) > day


def _present_breach_as_of(record: entries.Record, actions: list[entries.Record], day: date) -> None:
    """Stand a breach on ``day``: later milestones have not happened.

    Containment, both notifications, closure and action completion
    are dated, so each one after ``day`` is hidden and the breach
    reads open again at the latest milestone reached by then. The
    investigating step and an action's creation carry no day of
    their own, so they stand as recorded rather than inventing one.
    """
    if _after(record, "contained_on", day):
        record["contained_on"] = None
        record["containment_note"] = ""
    for field in ("regulator_notified_on", "subjects_notified_on"):
        if _after(record, field, day):
            record[field] = None
    if _after(record, "closed_on", day):
        record["closed_on"] = None
        record["root_cause"] = ""
        if record["regulator_notified_on"]:
            record["status"] = "notified"
        elif record["contained_on"]:
            record["status"] = "contained"
        else:
            record["status"] = "reported"
    elif record["status"] == "notified" and not record["regulator_notified_on"]:
        record["status"] = "contained" if record["contained_on"] else "reported"
    elif record["status"] == "contained" and not record["contained_on"]:
        record["status"] = "reported"
    for action in actions:
        if _after(action, "completed_on", day):
            action["completed_on"] = None
            action["evidence"] = ""
            action["status"] = "open"


def breach_detail(
    conn: entries.Conn, breach_id: int, *, as_of: date | None = None, restricted: bool = True
) -> entries.Record:
    record = helpers.row_dict(helpers.get_row(conn, "data_breaches", breach_id))
    day = as_of or date.today()
    actions = helpers.select_rows(
        conn, "breach_actions WHERE breach_id = ? ORDER BY due_on, id", (breach_id,)
    )
    _present_breach_as_of(record, actions, day)
    record["actions"] = actions
    record["open_actions"] = sum(1 for a in actions if a["status"] == "open")
    record["overdue_actions"] = sum(
        1 for a in actions if a["status"] == "open" and date.fromisoformat(str(a["due_on"])) < day
    )
    record["regulator_overdue"] = bool(
        record["status"] != "closed"
        and not record["regulator_notified_on"]
        and date.fromisoformat(str(record["regulator_due_on"])) < day
    )
    record["regulator_due_soon"] = bool(
        record["status"] != "closed"
        and not record["regulator_notified_on"]
        and day <= date.fromisoformat(str(record["regulator_due_on"])) <= day + timedelta(days=1)
    )
    if not restricted:
        record.pop("summary", None)
        record.pop("root_cause", None)
        record.pop("containment_note", None)
    return record


def add_breach(
    store: Store,
    actor: str,
    *,
    summary: str,
    discovered_on: object = None,
    category: str = "other",
    severity: str = "medium",
    occurred_on: object = None,
    affected_count: int = 0,
    owner_staff_id: int | None = None,
    reference: str = "",
) -> entries.Record:
    actor, summary = helpers.actor_text(actor, summary, "summary", 2000)
    discovered = (
        validation.parse_date(discovered_on, "discovered_on")
        if discovered_on is not None
        else date.today()
    )
    validation.require_not_future(discovered, "discovered_on")
    occurred = validation.optional_date(occurred_on, "occurred_on")
    if occurred is not None:
        validation.require_not_future(occurred, "occurred_on")
    if occurred and occurred > discovered:
        raise ValidationError("occurred_on cannot be after discovered_on")
    category = validation.require_choice(category, "category", BREACH_CATEGORIES)
    severity, affected_count = helpers.choice_int(
        severity, "severity", BREACH_SEVERITIES, affected_count, "affected_count", 0, 10_000_000
    )
    reference = validation.optional_text(reference, "reference", max_len=80).upper()
    regulator_due = discovered + timedelta(days=3)
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        if (
            reference
            and helpers.first_row(
                conn, "SELECT id FROM data_breaches WHERE reference = ?", (reference,)
            )
            is not None
        ):
            raise RuleError(f"breach reference {reference} already exists")
        breach_id = helpers.insert_fields(
            conn,
            "data_breaches",
            "reference category severity summary occurred_on "
            "discovered_on regulator_due_on affected_count "
            "owner_staff_id",
            (
                reference or "PENDING",
                category,
                severity,
                summary,
                entries.iso_or_none(occurred),
                discovered.isoformat(),
                regulator_due.isoformat(),
                affected_count,
                owner_staff_id,
            ),
        )
        if not reference:
            conn.execute(
                "UPDATE data_breaches SET reference = ? WHERE id = ?",
                (f"BR-{breach_id:04d}", breach_id),
            )
        # Audit detail carries severity only, never the summary.
        return audited(
            conn,
            actor,
            "data.breach.add",
            "data_breaches",
            breach_id,
            breach_detail,
            severity,
            as_of=discovered,
        )


def transition_breach(
    store: Store,
    actor: str,
    breach_id: int,
    *,
    to_status: str,
    on: object = None,
    note: str = "",
    regulator_notified_on: object = None,
    subjects_notified_on: object = None,
    root_cause: str = "",
) -> entries.Record:
    actor, to_status, day, note = helpers.transition_inputs(
        actor,
        to_status,
        ("contained", "investigating", "notified", "closed"),
        on,
        note,
        "to_status/on/note:2000",
    )
    validation.require_not_future(day, "on")
    root_cause = validation.optional_text(root_cause, "root_cause", max_len=2000)
    regulator = validation.optional_date(regulator_notified_on, "regulator_notified_on")
    subjects = validation.optional_date(subjects_notified_on, "subjects_notified_on")
    allowed: dict[str, tuple[str, ...]] = {
        "contained": ("reported", "investigating"),
        "investigating": ("reported", "contained", "notified"),
        "notified": ("reported", "contained", "investigating"),
        "closed": ("contained", "investigating", "notified"),
    }
    with store.write() as conn:
        record = helpers.get_row(conn, "data_breaches", breach_id)
        if record["status"] not in allowed[to_status]:
            raise StateError(
                f"breach {breach_id} is {record['status']}; cannot move to {to_status}"
            )
        discovered = date.fromisoformat(str(record["discovered_on"]))
        if day < discovered:
            raise ValidationError("transition date cannot precede discovery")
        if to_status == "contained" and not note and not record["containment_note"]:
            raise ValidationError("containment needs a note describing what was contained")
        if to_status == "notified" and regulator is None and not record["regulator_notified_on"]:
            raise ValidationError("notified status needs regulator_notified_on")
        for label, value in (
            ("regulator_notified_on", regulator),
            ("subjects_notified_on", subjects),
        ):
            if value is not None and not (discovered <= value <= day):
                raise ValidationError(
                    f"{label} must fall between discovery and the transition date"
                )
        effective_root = helpers.or_stored(root_cause, record, "root_cause")
        effective_regulator = regulator or (
            date.fromisoformat(str(record["regulator_notified_on"]))
            if record["regulator_notified_on"]
            else None
        )
        if to_status == "closed":
            if not effective_root:
                raise RuleError("closing a breach needs a recorded root cause")
            open_actions = helpers.row_count(
                conn, "breach_actions WHERE breach_id = ? AND status = 'open'", (breach_id,)
            )
            if open_actions:
                raise RuleError(f"{open_actions} breach action(s) still open")
            if record["severity"] in ("high", "critical") and effective_regulator is None:
                raise RuleError("high/critical breaches need regulator notification before closure")
        conn.execute(
            "UPDATE data_breaches SET status = ?,"
            " containment_note = CASE WHEN ? = 'contained' AND ? != '' THEN ?"
            " ELSE containment_note END,"
            " contained_on = CASE WHEN ? = 'contained' THEN ? ELSE contained_on END,"
            " regulator_notified_on = COALESCE(?, regulator_notified_on),"
            " subjects_notified_on = COALESCE(?, subjects_notified_on),"
            " root_cause = CASE WHEN ? != '' THEN ? ELSE root_cause END,"
            " closed_on = CASE WHEN ? = 'closed' THEN ? ELSE closed_on END,"
            " updated_at = ? WHERE id = ?",
            (
                to_status,
                to_status,
                note,
                note,
                to_status,
                day.isoformat(),
                entries.iso_or_none(regulator),
                entries.iso_or_none(subjects),
                root_cause,
                root_cause,
                to_status,
                day.isoformat(),
                helpers.now_iso(),
                breach_id,
            ),
        )
        return audited(
            conn,
            actor,
            f"data.breach.{to_status}",
            "data_breaches",
            breach_id,
            breach_detail,
            str(record["severity"]),
            as_of=day,
        )


def add_breach_action(
    store: Store,
    actor: str,
    *,
    breach_id: int,
    title: str,
    due_on: object,
    owner_staff_id: int | None = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.parse_date(due_on, "due_on")
    with store.write() as conn:
        record = helpers.get_row(conn, "data_breaches", breach_id)
        if record["status"] == "closed":
            raise StateError(f"breach {breach_id} is closed")
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        helpers.insert_audited(
            conn,
            actor,
            "breach_actions",
            "data.breach.action.add",
            "breach_id title owner_staff_id due_on",
            (breach_id, title, owner_staff_id, due.isoformat()),
            audit_detail=f"breach={breach_id}",
        )
        return breach_detail(conn, breach_id)


def resolve_breach_action(
    store: Store, actor: str, action_id: int, *, status: str, evidence: str = "", on: object = None
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, status, "status", ("done", "dropped"))
    evidence = validation.optional_text(evidence, "evidence")
    if not evidence:
        raise ValidationError(f"marking a breach action {status} needs evidence or a reason")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        action = helpers.get_row(conn, "breach_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"breach action {action_id} is {action['status']}")
        helpers.update_audited(
            conn,
            actor,
            "breach_actions",
            action_id,
            f"data.breach.action.{status}",
            "status evidence completed_on",
            (status, evidence, day.isoformat()),
            audit_detail=evidence[:120],
        )
        return breach_detail(conn, int(action["breach_id"]), as_of=day)


def list_breaches(
    store: Store, *, status: str | None = None, severity: str | None = None, as_of: object = None
) -> list[entries.Record]:
    """Breaches discovered by the as-of day, without summaries.

    Metadata and posture only. The status filter judges the
    presented status, so a breach closed after the day still
    lists as open on that day.
    """
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    if status is not None:
        validation.require_choice(status, "status", BREACH_STATUSES)
    if severity is not None:
        validation.require_choice(severity, "severity", BREACH_SEVERITIES)
    rows = helpers.select_rows(
        store.conn,
        "data_breaches WHERE discovered_on <= ? ORDER BY discovered_on DESC, id DESC",
        (day.isoformat(),),
    )
    listed = [
        breach_detail(store.conn, int(row["id"]), as_of=day, restricted=False) for row in rows
    ]
    return [
        record
        for record in listed
        if (status is None or record["status"] == status)
        and (severity is None or record["severity"] == severity)
    ]


def _data_protection_report_body(store: Store, day: date) -> entries.Record:
    requests = list_requests(store, as_of=day)
    breaches = list_breaches(store, as_of=day)
    open_requests = [r for r in requests if r["open"]]
    completed = [r for r in requests if r["status"] == "completed" and r["completed_on"]]
    durations = [
        (
            date.fromisoformat(str(r["completed_on"])) - date.fromisoformat(str(r["received_on"]))
        ).days
        for r in completed
    ]
    open_breaches = [b for b in breaches if b["status"] != "closed"]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "requests": len(requests),
            "open_requests": len(open_requests),
            "overdue_requests": sum(1 for r in open_requests if r["overdue"]),
            "requests_due_7d": sum(1 for r in open_requests if r["due_soon"]),
            "unassigned_open_requests": sum(1 for r in open_requests if not r["assigned_staff_id"]),
            "identity_pending": sum(1 for r in open_requests if not r["identity_verified_on"]),
            "completed_requests": len(completed),
            "median_completion_days": statistics.median(durations) if durations else None,
            "breaches": len(breaches),
            "open_breaches": len(open_breaches),
            "regulator_overdue": sum(1 for b in open_breaches if b["regulator_overdue"]),
            "unnotified_high_severity": sum(
                1
                for b in open_breaches
                if b["severity"] in ("high", "critical") and not b["regulator_notified_on"]
            ),
            "open_breach_actions": sum(int(b["open_actions"]) for b in open_breaches),
            "overdue_breach_actions": sum(int(b["overdue_actions"]) for b in open_breaches),
            "people_affected_open": sum(int(b["affected_count"]) for b in open_breaches),
        },
        "requests_by_kind": {
            kind: sum(1 for r in requests if r["kind"] == kind) for kind in REQUEST_KINDS
        },
        "overdue_requests": [r for r in open_requests if r["overdue"]],
        "regulator_overdue_breaches": [b for b in open_breaches if b["regulator_overdue"]],
        "open_breaches": open_breaches,
    }


data_protection_report = listing.report_maker(_data_protection_report_body)
