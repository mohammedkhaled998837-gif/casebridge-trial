"""Workplace safety incidents and near misses.

Operations only. This log covers harm and near misses affecting
staff, volunteers and visitors on clinic premises or outreach —
distinct from the restricted safeguarding log, which concerns
clients. Medical detail is never stored: record what happened and
what will change, not diagnoses or treatment. Whether an incident
must be reported to an external body is a flag recorded by staff
(``external_report_required``); Casebridge makes no such
determination and gives no advice. Investigation is by someone
other than the reporter, corrective actions gate closure, and
descriptions never export as a CSV register.
"""

from datetime import date

from . import helpers, listing, validation
from .entries import Conn, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

INCIDENT_KINDS = ("injury", "near_miss", "property_damage", "security", "ill_health", "other")
SEVERITIES = validation.SEVERITIES
INCIDENT_STATUSES = ("reported", "investigating", "action_plan", "closed")
ACTION_STATUSES = ("open", "in_progress", "completed", "cancelled")
TRANSITIONS = {
    "reported": ("investigating", "closed"),
    "investigating": ("action_plan", "closed"),
    "action_plan": ("closed",),
    "closed": (),
}


def _validate_triage_targets(triage_targets: dict[str, int] | None) -> dict[str, int] | None:
    """The clinic's own triage targets, or None = not assessed.

    There is no external source for how fast each severity must be
    triaged, so the program invents no target: a dict must name
    every severity explicitly, and None means triage overdue is
    not assessed at all.
    """
    if triage_targets is None:
        return None
    if not isinstance(triage_targets, dict):
        raise ValidationError("triage_targets must name a target for every severity")
    unknown = sorted(set(triage_targets) - set(SEVERITIES))
    if unknown:
        raise ValidationError(f"triage_targets has unknown severity: {', '.join(unknown)}")
    missing = [severity for severity in SEVERITIES if severity not in triage_targets]
    if missing:
        raise ValidationError(
            "triage_targets is missing the clinic's target for: " + ", ".join(missing)
        )
    return {
        severity: validation.require_int(
            triage_targets[severity], f"triage_targets.{severity}", minimum=0, maximum=3650
        )
        for severity in SEVERITIES
    }


def _staff_name(conn: Conn, staff_id: int | None) -> OptText:
    if staff_id is None:
        return None
    return str(helpers.get_row(conn, "staff", staff_id)["name"])


def incident_detail(
    conn: Conn,
    incident_id: int,
    *,
    as_of: date | None = None,
    triage_targets: dict[str, int] | None = None,
) -> Record:
    day = as_of or date.today()
    incident = helpers.row_dict(helpers.get_row(conn, "safety_incidents", incident_id))
    incident["reported_by_name"] = _staff_name(conn, int(incident["reported_by_staff_id"]))
    incident["investigator_name"] = _staff_name(conn, incident["investigator_staff_id"])
    incident["external_report_required"] = bool(incident["external_report_required"])
    actions = helpers.select_rows(
        conn, "safety_actions WHERE incident_id = ? ORDER BY due_on, id", (incident_id,)
    )
    for action in actions:
        action["owner_name"] = _staff_name(conn, int(action["owner_staff_id"]))
        action["overdue"] = (
            action["status"] in ("open", "in_progress") and str(action["due_on"]) < day.isoformat()
        )
    incident["actions"] = actions
    incident["open_actions"] = sum(1 for a in actions if a["status"] in ("open", "in_progress"))
    incident["overdue_actions"] = sum(1 for a in actions if a["overdue"])
    reported = date.fromisoformat(str(incident["reported_on"]))
    incident["days_open"] = (
        (date.fromisoformat(str(incident["closed_on"])) - reported).days
        if incident["closed_on"]
        else (day - reported).days
    )
    targets = _validate_triage_targets(triage_targets)
    awaiting = incident["investigator_staff_id"] is None and incident["status"] != "closed"
    incident["triage_target_days"] = (
        targets[str(incident["severity"])] if targets is not None else None
    )
    incident["triage_overdue"] = (
        None
        if targets is None and awaiting
        else bool(
            awaiting
            and targets is not None
            and (day - reported).days > targets[str(incident["severity"])]
        )
    )
    incident["external_report_outstanding"] = bool(
        incident["external_report_required"] and not incident["external_reported_on"]
    )
    return incident


def report_incident(
    store: Store,
    actor: str,
    *,
    reference: str,
    description: str,
    occurred_on: object,
    reported_by_staff_id: int,
    kind: str = "near_miss",
    severity: str = "low",
    reported_on: object = None,
    premises_id: int | None = None,
    location_detail: str = "",
    external_report_required: bool = False,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=40).upper()
    description = validation.require_text(description, "description", max_len=2000)
    kind = validation.require_choice(kind, "kind", INCIDENT_KINDS)
    severity = validation.require_choice(severity, "severity", SEVERITIES)
    occurred = validation.require_not_future(
        validation.parse_date(occurred_on, "occurred_on"), "occurred_on"
    )
    reported = (
        validation.require_not_future(
            validation.parse_date(reported_on, "reported_on"), "reported_on"
        )
        if reported_on is not None
        else date.today()
    )
    if reported < occurred:
        raise ValidationError("reported_on must not be before occurred_on")
    location_detail = validation.optional_text(location_detail, "location_detail")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, reported_by_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute(
            "SELECT id FROM safety_incidents WHERE reference = ?", (reference,)
        ).fetchone():
            raise RuleError(f"safety incident reference {reference} already exists")
        incident_id = helpers.insert_fields(
            conn,
            "safety_incidents",
            "reference kind severity occurred_on reported_on "
            "reported_by_staff_id premises_id location_detail "
            "description external_report_required note",
            (
                reference,
                kind,
                severity,
                occurred.isoformat(),
                reported.isoformat(),
                reported_by_staff_id,
                premises_id,
                location_detail,
                description,
                1 if external_report_required else 0,
                note,
            ),
        )
        # Audit carries the reference and severity only, never the description.
        helpers.audit(
            conn, actor, "safety.report", "safety_incidents", incident_id, f"{reference} {severity}"
        )
        return incident_detail(conn, incident_id, as_of=reported)


def _assign_investigator_body(
    conn: Conn, incident: Record, incident_id: int, investigator_staff_id: int
) -> tuple[Record, str]:
    if incident["status"] == "closed":
        raise StateError(f"safety incident {incident_id} is closed")
    if investigator_staff_id == int(incident["reported_by_staff_id"]):
        raise RuleError("the reporter cannot investigate their own incident")
    helpers.active_staff(conn, investigator_staff_id)
    status = "investigating" if incident["status"] == "reported" else incident["status"]
    return {"investigator_staff_id": investigator_staff_id, "status": status}, ""


assign_investigator = listing.assign_maker(
    "safety_incidents", "safety.assign", incident_detail, _assign_investigator_body
)


def record_external_report(
    store: Store, actor: str, incident_id: int, *, reported_on: object
) -> Record:
    """Record that staff made the external report they flagged as required."""
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(
        validation.parse_date(reported_on, "reported_on"), "reported_on"
    )
    with store.write() as conn:
        incident = helpers.get_row(conn, "safety_incidents", incident_id)
        if not incident["external_report_required"]:
            raise RuleError("this incident was not flagged as requiring an external report")
        if incident["external_reported_on"]:
            raise StateError("the external report is already recorded")
        if day < date.fromisoformat(str(incident["occurred_on"])):
            raise ValidationError("external report date must not precede the incident")
        helpers.update_fields(
            conn, "safety_incidents", incident_id, "external_reported_on", (day.isoformat(),)
        )
        helpers.audit(conn, actor, "safety.external_report", "safety_incidents", incident_id)
        return incident_detail(conn, incident_id, as_of=day)


def add_action(
    store: Store, actor: str, *, incident_id: int, title: str, owner_staff_id: int, due_on: object
) -> Record:
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    due = validation.parse_date(due_on, "due_on")
    with store.write() as conn:
        incident = helpers.get_row(conn, "safety_incidents", incident_id)
        if incident["status"] == "closed":
            raise StateError(f"safety incident {incident_id} is closed")
        if due < date.fromisoformat(str(incident["reported_on"])):
            raise ValidationError("due_on must not be before the incident was reported")
        helpers.active_staff(conn, owner_staff_id)
        action_id = helpers.insert_fields(
            conn,
            "safety_actions",
            "incident_id title owner_staff_id due_on",
            (incident_id, title, owner_staff_id, due.isoformat()),
        )
        if incident["status"] in ("reported", "investigating"):
            helpers.update_fields(conn, "safety_incidents", incident_id, "status", ("action_plan",))
        helpers.audit(conn, actor, "safety.action_add", "safety_actions", action_id)
        return incident_detail(conn, incident_id)


def complete_action(
    store: Store,
    actor: str,
    action_id: int,
    *,
    on: object = None,
    completion_note: str = "",
    cancel: bool = False,
) -> Record:
    actor = helpers.require_actor(actor)
    day = (
        validation.require_not_future(validation.parse_date(on, "on"), "on")
        if on is not None
        else date.today()
    )
    completion_note = validation.optional_text(completion_note, "completion_note")
    with store.write() as conn:
        action = helpers.get_row(conn, "safety_actions", action_id)
        if action["status"] not in ("open", "in_progress"):
            raise StateError(f"safety action {action_id} is {action['status']}")
        if cancel and not completion_note:
            raise ValidationError("cancelling a safety action requires a note")
        status = "cancelled" if cancel else "completed"
        helpers.update_fields(
            conn,
            "safety_actions",
            action_id,
            "status completed_on completion_note",
            (status, day.isoformat() if not cancel else None, completion_note),
        )
        helpers.audit(conn, actor, "safety.action_complete", "safety_actions", action_id, status)
        return incident_detail(conn, int(action["incident_id"]), as_of=day)


def transition_incident(
    store: Store,
    actor: str,
    incident_id: int,
    *,
    to_status: str,
    on: object = None,
    closure_note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "status", INCIDENT_STATUSES)
    day = (
        validation.require_not_future(validation.parse_date(on, "on"), "on")
        if on is not None
        else date.today()
    )
    closure_note = validation.optional_text(closure_note, "closure_note")
    with store.write() as conn:
        incident = helpers.get_row(conn, "safety_incidents", incident_id)
        current = str(incident["status"])
        if to_status not in TRANSITIONS[current]:
            raise StateError(
                f"safety incident {incident_id} is {current}; cannot become {to_status}"
            )
        if to_status == "investigating" and not incident["investigator_staff_id"]:
            raise RuleError("assign an investigator before moving to investigating")
        if to_status == "action_plan":
            detail = incident_detail(conn, incident_id, as_of=day)
            if not detail["actions"]:
                raise RuleError("action_plan requires at least one corrective action")
        if to_status == "closed":
            if not closure_note:
                raise ValidationError("closing a safety incident requires a closure note")
            detail = incident_detail(conn, incident_id, as_of=day)
            if detail["open_actions"]:
                raise RuleError(
                    f"cannot close with {detail['open_actions']} open corrective action(s)"
                )
            if detail["external_report_outstanding"]:
                raise RuleError("cannot close: the flagged external report has not been recorded")
            if (
                incident["severity"] in ("high", "critical")
                and not incident["investigator_staff_id"]
            ):
                raise RuleError("high/critical incidents need an investigator before closure")
            helpers.update_fields(
                conn,
                "safety_incidents",
                incident_id,
                "status closed_on closure_note",
                ("closed", day.isoformat(), closure_note),
            )
        else:
            helpers.update_fields(conn, "safety_incidents", incident_id, "status", (to_status,))
        helpers.audit(conn, actor, "safety.transition", "safety_incidents", incident_id, to_status)
        return incident_detail(conn, incident_id, as_of=day)


list_incidents = listing.detail_lister(
    "safety_incidents|occurred_on DESC, id DESC|status:str? severity:str? as_of:object",
    incident_detail,
    ("choice:status;choice:severity;day", INCIDENT_STATUSES, SEVERITIES),
)


def safety_report(
    store: Store,
    *,
    as_of: object = None,
    critical_triage_days: int | None,
    high_triage_days: int | None,
    medium_triage_days: int | None,
    low_triage_days: int | None,
) -> Record:
    """Safety report; triage judged only by the clinic's targets.

    The four ``*_triage_days`` must be passed explicitly: numbers
    are the clinic's own choice for each severity, and all None
    means triage overdue is not assessed. The program invents no
    target of its own.
    """
    given = {
        "critical": critical_triage_days,
        "high": high_triage_days,
        "medium": medium_triage_days,
        "low": low_triage_days,
    }
    if all(value is None for value in given.values()):
        targets = None
    elif any(value is None for value in given.values()):
        missing = ", ".join(
            f"{severity}_triage_days" for severity, value in given.items() if value is None
        )
        raise ValidationError(f"missing the clinic's triage target: {missing}")
    else:
        targets = _validate_triage_targets(
            {severity: value for severity, value in given.items() if value is not None}
        )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    incidents = [
        incident_detail(store.conn, int(i["id"]), as_of=day, triage_targets=targets)
        for i in list_incidents(store, as_of=day)
    ]
    open_incidents = [i for i in incidents if i["status"] != "closed"]
    by_kind = helpers.group_entries(incidents, "kind")
    by_severity = helpers.group_entries(incidents, "severity")
    closed = [i for i in incidents if i["status"] == "closed"]
    # Monthly trend by occurred month: counts only, no descriptions.
    trend: dict[str, dict[str, int]] = {}
    for incident in incidents:
        month = str(incident["occurred_on"])[:7]
        bucket = trend.setdefault(month, {"total": 0, "near_miss": 0, "injury": 0})
        bucket["total"] += 1
        if incident["kind"] in ("near_miss", "injury"):
            bucket[str(incident["kind"])] += 1
    return {
        "as_of": day.isoformat(),
        "triage_targets": targets,
        "incidents": incidents,
        "open_incidents": open_incidents,
        "triage_overdue": [i for i in open_incidents if i["triage_overdue"]],
        "external_outstanding": [i for i in incidents if i["external_report_outstanding"]],
        "overdue_actions": [
            {**action, "incident_reference": i["reference"]}
            for i in open_incidents
            for action in i["actions"]
            if action["overdue"]
        ],
        "by_kind": by_kind,
        "monthly_trend": dict(sorted(trend.items())),
        "by_severity": by_severity,
        "near_miss_share_pct": (
            round(100 * by_kind.get("near_miss", 0) / len(incidents)) if incidents else 0
        ),
        "median_days_to_close": (
            sorted(int(i["days_open"]) for i in closed)[len(closed) // 2] if closed else None
        ),
        "totals": {
            "incidents": len(incidents),
            "open": len(open_incidents),
            "closed": len(closed),
            "triage_overdue": (
                None if targets is None else sum(1 for i in open_incidents if i["triage_overdue"])
            ),
            "overdue_actions": sum(int(i["overdue_actions"]) for i in open_incidents),
            "external_outstanding": sum(1 for i in incidents if i["external_report_outstanding"]),
        },
    }
