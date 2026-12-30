"""Accreditation corrective actions, assessor visits and reporting."""

from datetime import date

from . import entries, helpers, listing, validation
from .accreditation import (
    ACTION_STATUSES,
    CYCLE_STATUSES,
    FRAMEWORK_STATUSES,
    VISIT_STATUSES,
    add_criterion,
    checked_partial_credit,
    cycle_readiness,
)
from .audit_tail import audit_row
from .errors import ConflictError, RuleError, StateError
from .store import Store


def seed_default_criteria(store: Store, actor: str, framework_id: object) -> entries.Record:
    """Seed a starter standard covering the usual clinic quality areas."""
    actor = helpers.require_actor(actor)
    defaults = (
        ("GOV-1", "Board oversight and conflicts register", "governance", True, 3),
        ("QA-1", "Independent case-file review programme", "casework_quality", True, 3),
        ("ACC-1", "Language access plan in place", "access", False, 2),
        ("PPL-1", "Supervision for every caseworker", "people", True, 2),
        ("FIN-1", "Grant reporting packs submitted on time", "finance", False, 2),
        ("SG-1", "Safeguarding log with response windows", "safeguarding", True, 3),
        ("DP-1", "Records retention schedule and destruction log", "data_protection", True, 2),
        ("EQ-1", "Equality monitoring with small-cell suppression", "access", False, 1),
    )
    created: list[entries.Record] = []
    skipped: entries.StrList = []
    with store.write():
        helpers.get_row(store.conn, "accreditation_frameworks", framework_id)
        existing = {
            str(r["code"])
            for r in store.conn.execute(
                "SELECT code FROM accreditation_criteria WHERE framework_id = ?", (framework_id,)
            ).fetchall()
        }
        for code, title, category, mandatory, weight in defaults:
            if code in existing:
                skipped.append(code)
                continue
            created.append(
                add_criterion(
                    store,
                    actor,
                    framework_id=framework_id,
                    code=code,
                    title=title,
                    category=category,
                    mandatory=mandatory,
                    weight=weight,
                )
            )
    return {"created": created, "created_count": len(created), "skipped": skipped}


def create_action(
    store: Store,
    actor: str,
    *,
    cycle_id: object,
    title: object,
    assessment_id: object = None,
    owner_staff_id: object = None,
    due_on: object = None,
) -> entries.Record:
    actor, title_v = helpers.actor_text(actor, title, "title", 300)
    due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        helpers.get_row(conn, "accreditation_cycles", cycle_id)
        if assessment_id is not None:
            assessment = helpers.get_row(conn, "accreditation_assessments", assessment_id)
            if helpers.row_int(assessment, "cycle_id") != int(str(cycle_id)):
                raise RuleError("assessment belongs to a different cycle")
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id, "action owner")
        return helpers.insert_row(
            conn,
            actor,
            "accreditation_actions",
            "accreditation.action_created",
            cycle_id=cycle_id,
            assessment_id=assessment_id,
            title=title_v,
            owner_staff_id=owner_staff_id,
            due_on=due,
        )


def transition_action(
    store: Store,
    actor: str,
    action_id: object,
    *,
    to_status: object,
    evidence: object = "",
    on: object = None,
) -> entries.Record:
    actor, status, evidence_v = helpers.actor_choice_note(
        actor, to_status, "status", ACTION_STATUSES, evidence, note_field="evidence"
    )
    day = validation.optional_date(on, "on") or date.today()
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_actions", action_id)
        allowed = helpers.transitions(
            "open>in_progress,done,dropped;in_progress>done,dropped,open;done>;dropped>"
        )
        helpers.check_transition(row["status"], allowed, status, "accreditation action")
        if status == "done" and not (helpers.or_stored(evidence_v, row, "evidence")):
            raise RuleError("completing an accreditation action requires evidence")
        if status == "dropped" and not evidence_v:
            raise RuleError("dropping an accreditation action requires a recorded reason")
        helpers.update_fields(
            conn,
            "accreditation_actions",
            action_id,
            status=status,
            evidence=helpers.or_stored(evidence_v, row, "evidence"),
            completed_on=day.isoformat() if status == "done" else row["completed_on"],
        )
        return audit_row(
            conn,
            actor,
            "accreditation.action_transition",
            "accreditation_actions",
            action_id,
            status,
        )


def schedule_visit(
    store: Store,
    actor: str,
    *,
    cycle_id: object,
    visit_on: object,
    assessor_name: object = "",
    mode: object = "in_person",
) -> entries.Record:
    actor, day = helpers.actor_date(actor, visit_on, "visit_on")
    assessor = validation.optional_text(assessor_name, "assessor_name", max_len=200)
    mode_v = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    with store.write() as conn:
        cycle = helpers.get_row(conn, "accreditation_cycles", cycle_id)
        if cycle["status"] in ("awarded", "refused", "expired"):
            raise StateError(f"visits cannot be scheduled for a {cycle['status']} cycle")
        clash = helpers.first_row(
            conn,
            "SELECT id FROM accreditation_visits WHERE cycle_id = ? AND visit_on = ?"
            " AND status = 'scheduled'",
            (cycle_id, day.isoformat()),
        )
        if clash is not None:
            raise ConflictError("an assessor visit is already scheduled that day")
        return helpers.insert_row(
            conn,
            actor,
            "accreditation_visits",
            "accreditation.visit_scheduled",
            cycle_id=cycle_id,
            visit_on=day,
            assessor_name=assessor,
            mode=mode_v,
        )


def resolve_visit(
    store: Store,
    actor: str,
    visit_id: object,
    *,
    to_status: object,
    outcome: object = "",
    report_ref: object = "",
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", VISIT_STATUSES)
    if status == "scheduled":
        raise RuleError("visits cannot return to scheduled")
    outcome_v = validation.optional_text(outcome, "outcome")
    report_v = validation.optional_text(report_ref, "report_ref", max_len=500)
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_visits", visit_id)
        if row["status"] != "scheduled":
            raise StateError(f"visit is already {row['status']}")
        if status == "completed" and not outcome_v:
            raise RuleError("completing a visit requires an outcome")
        helpers.update_fields(
            conn,
            "accreditation_visits",
            visit_id,
            status=status,
            outcome=helpers.or_stored(outcome_v, row, "outcome"),
            report_ref=helpers.or_stored(report_v, row, "report_ref"),
        )
        return audit_row(
            conn, actor, "accreditation.visit_resolved", "accreditation_visits", visit_id, status
        )


def accreditation_report(
    store: Store, *, as_of: object = None, partial_credit_percent: int | None
) -> entries.Record:
    """Accreditation report; partial credit is the clinic's choice.

    ``partial_credit_percent`` must be passed explicitly: a number is
    the clinic's own policy for what a partial criterion earns, and
    None means readiness with partials is not assessed. The program
    invents no fraction of its own.
    """
    partial_credit_percent = checked_partial_credit(partial_credit_percent)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    conn = store.conn
    cycles = list_cycles(store)
    cycle_rows: list[entries.Record] = []
    for cycle in cycles:
        readiness = cycle_readiness(
            store, cycle["id"], partial_credit_percent=partial_credit_percent
        )
        cycle_rows.append(
            {
                "cycle_id": cycle["id"],
                "title": cycle["title"],
                "status": cycle["status"],
                "readiness_pct": readiness["readiness_pct"],
                "ready_to_submit": readiness["ready_to_submit"],
                "mandatory_unmet": readiness["mandatory_unmet"],
                "open_actions": readiness["open_actions"],
                "target_on": cycle["target_on"],
                "expires_on": cycle["expires_on"],
                "blockers": readiness["blockers"],
            }
        )
    actions = helpers.select_rows(conn, "accreditation_actions ORDER BY id")
    overdue_actions = [
        a
        for a in actions
        if a["status"] in ("open", "in_progress")
        and a["due_on"]
        and helpers.before_day(a, "due_on", day)
    ]
    expiring = [
        c
        for c in cycles
        if c["status"] in ("awarded", "conditional")
        and c["expires_on"]
        and day.isoformat()
        <= str(c["expires_on"])
        <= date.fromordinal(day.toordinal() + 180).isoformat()
    ]
    expired_unmarked = [
        c
        for c in cycles
        if c["status"] in ("awarded", "conditional")
        and c["expires_on"]
        and helpers.before_day(c, "expires_on", day)
    ]
    return {
        "as_of": day.isoformat(),
        "partial_credit_percent": partial_credit_percent,
        "totals": {
            "frameworks": len(list_frameworks(store)),
            "cycles": len(cycles),
            **helpers.field_totals(cycles, "status", "awarded conditional"),
            "in_progress": sum(
                1
                for c in cycles
                if c["status"]
                in (
                    "preparing",
                    "self_assessment",
                    "evidence_review",
                    "visit_scheduled",
                    "submitted",
                )
            ),
            "open_actions": sum(1 for a in actions if a["status"] in ("open", "in_progress")),
        },
        "cycles": cycle_rows,
        "overdue_actions": overdue_actions,
        "expiring_within_180d": expiring,
        "expired_unmarked": expired_unmarked,
    }


list_frameworks = listing.row_lister(
    "accreditation_frameworks f|f.id|status:object",
    "f.*, (SELECT COUNT(*) FROM accreditation_criteria c WHERE c.framework_id = f.id) "
    "AS criterion_count",
    ("choice:f.status:status", FRAMEWORK_STATUSES),
)


list_cycles = listing.row_lister(
    "accreditation_cycles|id|status:object", "*", ("choice:status", CYCLE_STATUSES)
)


list_actions = listing.row_lister(
    "accreditation_actions|id|status:object", "*", ("choice:status", ACTION_STATUSES)
)


def list_criteria(
    store: Store, *, framework_id: object, category: object = None
) -> list[entries.Record]:
    from .accreditation import CRITERION_CATEGORIES

    return listing.row_list(
        store,
        "accreditation_criteria|code",
        "*",
        (
            ("parent", "framework_id", framework_id, "accreditation_frameworks"),
            ("choice", "category", category, CRITERION_CATEGORIES),
        ),
    )
